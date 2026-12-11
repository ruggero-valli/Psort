"""The JSON API, end to end on the synthetic database (no network, no language models)."""
from datetime import timedelta

import numpy as np
import pytest

from conftest import DIM
from zenith_papers import embed, learn, quality, server

WEEK = {"date_from": "2026-11-02", "date_to": "2026-11-06"}


def new_list(client, **extra):
    r = client.post("/api/lists", json={**WEEK, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def rate(client, L, pid, v):
    pos = next(it["position"] for it in L["items"] if it["id"] == pid)
    return client.post("/api/vote", json={"list_id": L["list"]["id"], "paper_id": pid, "position": pos, "vote": v})


def star(client, L, pid):
    return client.post("/api/open", json={"paper_id": pid, "list_id": L["list"]["id"], "kind": "star"})


def item(client, lid, pid):
    return next(it for it in client.get(f"/api/lists/{lid}").json()["items"] if it["id"] == pid)


def test_options(client):
    r = client.get("/api/options").json()
    assert len(r["listings"]) == 7 and r["last_list"] is None and r["test_mode"] is False


def test_new_list_is_ranked_with_exploration(client):
    L = new_list(client)
    w = client.world
    ids = [it["id"] for it in L["items"]]
    assert sorted(ids) == sorted(w.arxiv) and L["listings"] == ["2026-11-0%d" % d for d in range(2, 7)]
    assert [it["position"] for it in L["items"]] == list(range(len(ids)))
    explored = [it["position"] for it in L["items"] if it["explore"]]
    assert explored[:3] == [9, 19, 29]
    plain = [pid for pid, it in zip(ids, L["items"]) if not it["explore"]]
    assert set(plain[:15]) <= set(w.interesting)                # cold start: library-like papers first
    assert L["list"]["model"] == "m3-cold"
    assert client.get("/api/options").json()["last_list"]["id"] == L["list"]["id"]


def test_new_list_errors(client):
    assert client.post("/api/lists", json={}).status_code == 400
    assert client.post("/api/lists", json={"date_from": "2026-11-07", "date_to": "2026-11-08"}).status_code == 400
    assert client.get("/api/lists/999").status_code == 404


def test_new_list_stops_when_arxiv_fails(client, monkeypatch):
    """No list of the few papers already known: the fetch failure is the answer."""
    from zenith_papers import fetch

    def offline(*args, **kw):
        raise OSError("no network")
    monkeypatch.setattr(fetch, "fetch_range", offline)
    r = client.post("/api/lists", json=WEEK)
    assert r.status_code == 502 and "no network" in r.json()["detail"]


def test_vote_tiers_and_star(client):
    L = new_list(client)
    lid, p = L["list"]["id"], client.world.arxiv[0]
    assert rate(client, L, p, 4).status_code == 400            # "to read" is the star, not a vote
    assert rate(client, L, p, 0).status_code == 400
    vid = rate(client, L, p, 3).json()["vote_id"]
    assert item(client, lid, p)["vote"] == 3
    star(client, L, p)
    it = item(client, lid, p)
    assert it["opened"] and it["vote"] == 3                    # the vote stays underneath the star
    rate(client, L, p, 1)                                      # a vote replaces the star
    it = item(client, lid, p)
    assert not it["opened"] and it["vote"] == 1
    assert client.post(f"/api/vote/{vid}/undo").json()["ok"]    # undoing an old, replaced vote: no effect
    it = item(client, lid, p)
    client.post(f"/api/vote/{it['vote_id']}/undo")
    assert item(client, lid, p)["vote"] is None
    star(client, L, p)
    star(client, L, p)                                         # opening again is not a new signal
    assert client.app and len(client.get("/api/reading").json()["items"]) == 1
    client.post(f"/api/unopen/{p}")
    assert not item(client, lid, p)["opened"]


def test_reading_list(client):
    L = new_list(client)
    a, b = client.world.arxiv[:2]
    star(client, L, a)
    star(client, L, b)
    r = client.get("/api/reading").json()
    assert {it["id"] for it in r["items"]} == {a, b} and r["n_other"] == 0
    client.post("/api/reading/archive", json={"paper_ids": [a]})
    assert [it["id"] for it in client.get("/api/reading").json()["items"]] == [b]
    read = client.get("/api/reading?archived=true").json()
    assert [it["id"] for it in read["items"]] == [a] and read["items"][0]["archived_at"]
    # marked as read: still "to read" for the ranking
    assert learn.labels(server.con())[L["list"]["id"]][a][0] == learn.STAR
    client.post("/api/reading/archive", json={"paper_ids": [a], "undo": True})
    client.post("/api/reading/unstar", json={"paper_ids": [a, b]})
    assert client.get("/api/reading").json()["items"] == []
    assert learn.labels(server.con()) == {}


def test_history(client):
    L = new_list(client)
    w = client.world
    rate(client, L, w.boring[0], 1)
    rate(client, L, w.interesting[1], 3)
    star(client, L, w.interesting[0])                          # star only: no vote row
    rate(client, L, w.interesting[2], 2)
    star(client, L, w.interesting[2])                          # star over a vote
    h = client.get("/api/history").json()
    assert h["total"] == 4
    rows = {r["id"]: r for r in h["items"]}
    assert rows[w.interesting[0]]["vote"] is None and rows[w.interesting[0]]["opened"]
    assert rows[w.interesting[0]]["position"] is not None
    tier = lambda t: {r["id"] for r in client.get(f"/api/history?tier={t}").json()["items"]}
    assert tier(4) == {w.interesting[0], w.interesting[2]}
    assert tier(3) == {w.interesting[1]} and tier(2) == set() and tier(1) == {w.boring[0]}
    found = client.get("/api/history", params={"q": "galaxy"}).json()["items"]
    assert [r["id"] for r in found] == [w.boring[0]]
    page = client.get("/api/history?limit=2&offset=2").json()
    assert len(page["items"]) == 2 and page["total"] == 4


def test_seen_papers_are_hidden_from_new_lists(client):
    L = new_list(client)
    w = client.world
    rate(client, L, w.boring[0], 1)
    star(client, L, w.interesting[0])
    client.post("/api/view", json={"list_id": L["list"]["id"], "paper_id": w.boring[1], "position": 5,
                                   "dwell_ms": 800})          # only displayed: comes back
    L2 = new_list(client)
    ids = {it["id"] for it in L2["items"]}
    assert L2["hidden_seen"] == 2 and w.boring[0] not in ids and w.interesting[0] not in ids
    assert w.boring[1] in ids
    assert len(new_list(client, include_seen=True)["items"]) == len(w.arxiv)


def test_new_list_retrains_on_new_labels(client):
    L = new_list(client)
    w = client.world
    for pid in w.interesting[:8]:
        star(client, L, pid)
    for pid in w.boring[:20]:
        rate(client, L, pid, 1)
    L2 = new_list(client, include_seen=True)
    assert L2["list"]["model"].startswith(learn.VERSION + "-")
    assert server.MODEL_FILE.exists()
    stamp = server.MODEL_FILE.stat().st_mtime_ns
    new_list(client, include_seen=True)                        # nothing changed: no retraining
    assert server.MODEL_FILE.stat().st_mtime_ns == stamp
    stats = client.get("/api/stats").json()
    assert stats["model"]["n_votes"] == 28


def test_search_filters_and_keeps_order(client, monkeypatch):
    L = new_list(client)
    r = client.post("/api/search", json={"query": "survey galaxy", "list_id": L["list"]["id"]}).json()
    ids = [it["id"] for it in r["items"]]
    assert set(ids) == set(client.world.boring) and r["n_searched"] == len(client.world.arxiv)
    parent = [it["id"] for it in L["items"] if it["id"] in set(ids)]
    assert ids == parent                                       # the list's interest order is kept
    assert r["list"]["kind"] == "search" and r["items"][0]["why"]["match"] == "contains all the words"
    monkeypatch.setattr(embed, "encode_queries", lambda texts: np.zeros((len(texts), DIM), np.float32))
    none = client.post("/api/search", json={"query": "zzzz qqqq", "list_id": L["list"]["id"]}).json()
    assert none["list"] is None
    assert client.post("/api/search", json={"query": "x", "list_id": 999}).status_code == 404


def test_stats(client):
    L = new_list(client)
    w = client.world
    star(client, L, w.interesting[0])
    rate(client, L, w.interesting[0], 3)                       # the vote removes the star
    star(client, L, w.interesting[1])
    rate(client, L, w.boring[0], 1)
    rate(client, L, w.boring[1], 2)
    s = client.get("/api/stats").json()
    (l,) = s["lists"]
    pos = {it["id"]: it["position"] for it in L["items"]}
    assert l["star_pos"] == [pos[w.interesting[1]]]
    assert l["vote_pos"] == {"1": [pos[w.boring[0]]], "2": [pos[w.boring[1]]], "3": [pos[w.interesting[0]]]}
    assert l["voted"] == 4 and l["n"] == len(w.arxiv)
    assert s["totals"]["stars"] == 1 and s["totals"]["votes_by_value"] == {"1": 1, "2": 1, "3": 1}
    # tiers 4, 3, 2, 1: six pairs, each right when the better paper sits higher (no exploration papers here)
    order = sorted([(pos[w.interesting[1]], 4), (pos[w.interesting[0]], 3), (pos[w.boring[1]], 2), (pos[w.boring[0]], 1)])
    right = sum(ta > tb for k, (_, ta) in enumerate(order) for _, tb in order[k + 1:])
    assert (l["pairs"], l["pairs_right"]) == (6, right)
    assert "acc" not in l                                     # too few pairs for an accuracy
    assert len(l["star_ranks"]) == 1 and l["top10"] in (0, 1) and len(l["depth_range"]) == 2
    cats = {c["category"]: c for c in s["tastes"]["categories"]}
    assert cats["astro-ph.SR"] == {"category": "astro-ph.SR", "rated": 2, "liked": 2, "stars": 1}
    assert cats["astro-ph.CO"]["liked"] == 0
    assert {"name": "Selma E. de Mink", "liked": 2, "stars": 1} in s["tastes"]["authors"]   # in both liked papers
    assert s["time"]["views"] == 0
    assert l["viewed_to"] == 0                                 # nothing shown yet
    for k in (0, 1, 4):                                        # went as far as position 4 (the fifth paper)
        client.post("/api/view", json={"list_id": L["list"]["id"], "paper_id": L["items"][k]["id"],
                                       "position": k, "dwell_ms": 500})
    (l,) = client.get("/api/stats").json()["lists"]
    assert (l["viewed"], l["viewed_to"]) == (3, 5)


def test_ranking_pairs_skip_exploration():
    items = [{"position": 0, "paper_id": "a", "explore": 0}, {"position": 1, "paper_id": "b", "explore": 1},
             {"position": 2, "paper_id": "c", "explore": 0}, {"position": 3, "paper_id": "d", "explore": 0}]
    rated = server.rated_of(items, {"a": 1, "b": 4, "c": 3, "d": 3})
    assert quality.pairs(rated) == (0, 2)                      # a below c and d; b skipped


def test_stars_count_at_the_model_rank():
    items = [{"position": 0, "paper_id": "a", "score": 3.0, "explore": 0},
             {"position": 1, "paper_id": "x", "score": -5.0, "explore": 1},   # shown early, ranked last
             {"position": 2, "paper_id": "b", "score": 2.0, "explore": 0}]
    assert [r["paper_id"] for r in server.model_order(items)] == ["a", "b", "x"]


@pytest.mark.parametrize("page", ["/", "/reading", "/history", "/stats", "/training", "/static/app.js", "/static/style.css"])
def test_pages_are_served(client, page):
    assert client.get(page).status_code == 200


def test_training_page_data_and_exclusions(client):
    L = new_list(client)
    w = client.world
    lid = L["list"]["id"]
    for pid in w.interesting[:6]:
        star(client, L, pid)
    for pid in w.boring[:10]:
        rate(client, L, pid, 1)
    t = client.get("/api/training").json()
    (row,) = t["lists"]
    assert (row["id"], row["n_rated"], row["n_used"]) == (lid, 16, 16)
    assert row["tiers"] == {"1": 10, "2": 0, "3": 0, "4": 6}
    assert t["imports"][0]["n_active"] == len(w.library) and t["library_active"] == len(w.library)
    assert t["model"] is None and t["stale"] and t["n_pairs_now"] == 60

    trained = client.post("/api/train").json()["model"]
    assert trained["n_pairs"] == 60 and not client.get("/api/training").json()["stale"]

    # one rating excluded: still shown (history, reading list) but not trained on
    client.post("/api/training/rating", json={"paper_id": w.interesting[0], "excluded": True})
    t = client.get("/api/training").json()
    assert t["lists"][0]["n_used"] == 15 and t["stale"] and t["n_pairs_now"] == 50
    h = {r["id"]: r for r in client.get("/api/history").json()["items"]}
    assert h[w.interesting[0]]["excluded"] and not h[w.interesting[1]]["excluded"]
    assert len(client.get("/api/reading").json()["items"]) == 6
    client.post("/api/training/rating", json={"paper_id": w.interesting[0], "excluded": False})
    # the whole list excluded: nothing to learn from
    client.post(f"/api/training/list/{lid}", json={"excluded": True})
    t = client.get("/api/training").json()
    assert t["lists"][0]["excluded_at"] and t["lists"][0]["n_used"] == 0 and t["n_pairs_now"] == 0
    assert all(r["excluded"] for r in client.get("/api/history").json()["items"])
    assert client.post("/api/train").json()["model"] is None and not server.MODEL_FILE.exists()
    client.post(f"/api/training/list/{lid}", json={"excluded": False})
    assert client.get("/api/training").json()["n_pairs_now"] == 60
    # stats still show excluded lists
    client.post(f"/api/training/list/{lid}", json={"excluded": True})
    assert len(client.get("/api/stats").json()["lists"]) == 1


def test_keywords_api(client):
    assert client.get("/api/keywords").json() == {"keywords": []}
    r = client.put("/api/keywords", json={"keywords": ["Be stars", "", "be stars", " stripped stars "]})
    assert r.json() == {"keywords": ["Be stars", "stripped stars"]}
    assert client.get("/api/keywords").json()["keywords"] == ["Be stars", "stripped stars"]


def test_delete_list(client):
    w = client.world
    A = new_list(client)
    star(client, A, w.interesting[0])
    rate(client, A, w.boring[0], 1)
    B = new_list(client)
    star(client, B, w.interesting[1])
    rate(client, B, w.boring[1], 1)
    client.post("/api/train")
    assert client.post(f"/api/training/list/{A['list']['id']}/delete").json() == {"ok": True}
    assert [l["id"] for l in client.get("/api/training").json()["lists"]] == [B["list"]["id"]]
    assert [p["id"] for p in client.get("/api/reading").json()["items"]] == [w.interesting[1]]
    assert {r["id"] for r in client.get("/api/history").json()["items"]} == {w.interesting[1], w.boring[1]}
    assert client.get("/api/training").json()["stale"]            # retrained at the next list
    assert client.get(f"/api/lists/{A['list']['id']}").status_code == 404
    assert client.post(f"/api/training/list/{A['list']['id']}/delete").status_code == 404


def test_new_list_deletes_lists_without_ratings(client):
    w = client.world
    A = new_list(client)
    rate(client, A, w.boring[0], 1)
    B = new_list(client)                                       # left without a rating
    client.post("/api/view", json={"list_id": B["list"]["id"], "paper_id": w.boring[1], "position": 0})
    assert client.get(f"/api/lists/{B['list']['id']}").status_code == 200   # the latest list: kept
    C = new_list(client, include_seen=True)
    assert client.get(f"/api/lists/{B['list']['id']}").status_code == 404
    assert client.get(f"/api/lists/{A['list']['id']}").status_code == 200
    assert client.get("/api/options").json()["last_list"]["id"] == C["list"]["id"]


def test_import_bibliography_upload(client, monkeypatch):
    from zenith_papers import fetch
    monkeypatch.setattr(fetch, "fetch_ids", lambda con, cfg, ids, progress=None: set())
    bib = "@article{a, title={Tidal locking}, author={Doe, Jane}, eprint={2301.00001}, year=2023}"
    r = client.post("/api/imports?name=mine.bib", content=bib.encode())
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["in_library"] == 1 and rep["with_arxiv_id"] == 1 and rep["not_found_on_arxiv"] == ["2301.00001"]
    t = client.get("/api/training").json()
    assert [i["name"] for i in t["imports"]] == ["mine.bib", "Zotero library"]
    assert client.post("/api/imports?name=x.bib", content=b"nothing in here").status_code == 400
    assert client.post("/api/imports?name=x.bib", content=b"@article{k, title={open").status_code == 400
    assert len(client.get("/api/training").json()["imports"]) == 2      # failed imports leave nothing
    # exclude, then delete the import
    iid = rep["import_id"]
    client.post(f"/api/training/import/{iid}", json={"excluded": True})
    assert client.get("/api/training").json()["library_active"] == len(client.world.library)
    client.post(f"/api/training/import/{iid}/delete")
    assert len(client.get("/api/training").json()["imports"]) == 1


def test_backup_download_and_restore(client):
    L = new_list(client)
    star(client, L, client.world.interesting[0])
    r = client.get("/api/backup?embeddings=false")
    assert r.status_code == 200 and r.headers["content-disposition"].startswith('attachment; filename="zenith-backup-')
    data = r.content
    rate(client, L, client.world.boring[0], 1)                 # after the backup
    assert client.post("/api/restore", content=b"junk").status_code == 400
    m = client.post("/api/restore", content=data).json()["manifest"]
    assert m["counts"]["stars"] == 1 and not m["embeddings"]
    h = client.get("/api/history").json()
    assert [r["id"] for r in h["items"]] == [client.world.interesting[0]]
    # embeddings are recomputed (here: refused, the test world has no models) only for papers without them
    assert server.con().execute("SELECT COUNT(*) FROM embeddings").fetchone()[0] == 0


def test_readable_exports(client):
    L = new_list(client)
    w = client.world
    star(client, L, w.interesting[0])
    rate(client, L, w.boring[0], 1)
    bib = client.get("/api/export/reading.bib")
    assert bib.headers["content-type"].startswith("text/x-bibtex")
    from zenith_papers import bibfiles
    (entry,) = bibfiles.read_bibtex(bib.text)
    assert entry["arxiv_id"] == w.interesting[0] and entry["authors"] == ["Selma E. de Mink", "Author 0"]
    client.post("/api/reading/archive", json={"paper_ids": [w.interesting[0]]})
    assert bibfiles.read_bibtex(client.get("/api/export/reading.bib?archived=false").text) == []
    csv_text = client.get("/api/export/ratings.csv").text.splitlines()
    assert csv_text[0].startswith("paper_id,tier,tier_name") and len(csv_text) == 3
    assert any(",4,to read," in line for line in csv_text) and any(",1,not for me," in line for line in csv_text)


def test_pages_and_scripts_are_revalidated(client):
    for page in ("/", "/training", "/static/pages.js", "/api/options"):
        assert client.get(page).headers["cache-control"] == "no-cache"


def test_backup_estimate(client):
    b = client.get("/api/training").json()["backup"]
    assert b["papers_embedded"] == 150 and b["with_mb"] > b["without_mb"] >= 0


def test_fresh_until_a_list_or_library_exists(client):
    assert client.get("/api/options").json()["fresh"] is False          # the world has a library
    client.world.con.execute("DELETE FROM library")
    client.world.con.execute("DELETE FROM imports")
    client.world.con.commit()
    assert client.get("/api/options").json()["fresh"] is True
    new_list(client)
    assert client.get("/api/options").json()["fresh"] is False


def test_lists_hold_only_the_chosen_categories(client):
    c = client.world.con
    c.execute("INSERT INTO fetched_days VALUES ('2026-11-02', '2026-11-10T00:00:00+00:00', 1)")
    c.commit()
    r = client.put("/api/settings", json={"arxiv": {"categories": ["astro-ph.SR"]}})
    assert r.status_code == 200 and r.json()["values"]["arxiv"]["categories"] == ["astro-ph.SR"]
    assert c.execute("SELECT COUNT(*) FROM fetched_days").fetchone()[0] == 0     # to be fetched again
    ids = [it["id"] for it in new_list(client)["items"]]
    assert sorted(ids) == sorted(client.world.interesting)                       # the astro-ph.SR papers
    assert client.put("/api/settings", json={"arxiv": {"categories": []}}).status_code == 400


def test_update_check(client, monkeypatch):
    from zenith_papers import updates
    monkeypatch.setattr(updates, "newer_release", lambda current: {"version": "9.0.0", "url": "u"})
    assert client.get("/api/update").json()["newer"] == {"version": "9.0.0", "url": "u"}
    client.put("/api/settings", json={"app": {"check_updates": False}})
    assert client.get("/api/update").json()["newer"] is None


def test_theme_is_set_in_every_page(client):
    pages = ["/", "/reading", "/history", "/stats", "/training", "/settings", "/welcome"]
    assert all('<html data-theme="system" lang="en">' in client.get(p).text for p in pages)
    assert client.put("/api/settings", json={"app": {"theme": "dark"}}).json()["values"]["app"]["theme"] == "dark"
    assert '<html data-theme="dark"' in client.get("/stats").text
    r = client.put("/api/settings", json={"app": {"theme": "pink"}})
    assert r.status_code == 400 and "system, light or dark" in r.json()["detail"]


def test_latest_announcement_from_the_rss_feed_alone(client, monkeypatch):
    """The RSS feed lists the latest announcement exactly: no query by submission date for it."""
    from zenith_papers import fetch, schedule
    latest = schedule.recent_listings(1)[0]
    ranges = []
    monkeypatch.setattr(fetch, "fetch_latest", lambda con, cfg, progress=None: (latest, []))
    monkeypatch.setattr(fetch, "fetch_range", lambda con, cfg, a, b, progress=None: ranges.append((a, b)) or 0)
    client.post("/api/lists", json={"last": 1})
    assert ranges == []
    client.post("/api/lists", json={"last": 3})
    assert len(ranges) == 1 and ranges[0][1] < latest
    # the feed still shows an older announcement: the latest one is found by submission date too
    monkeypatch.setattr(fetch, "fetch_latest", lambda con, cfg, progress=None: (latest - timedelta(days=1), []))
    client.post("/api/lists", json={"last": 1})
    assert len(ranges) == 2


def test_new_list_when_arxiv_refuses_requests(client, monkeypatch):
    import urllib.error

    from zenith_papers import fetch

    def busy(*args, **kw):
        raise urllib.error.HTTPError("http://x", 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(fetch, "fetch_range", busy)
    r = client.post("/api/lists", json=WEEK)
    assert r.status_code == 503 and "try again later" in r.json()["detail"]


def test_copies_of_the_database_are_shown_and_deleted(client, tmp_path):
    assert client.get("/api/training").json()["copies"]["n"] == 0
    (tmp_path / "t.sqlite.schema4.bak").write_bytes(b"x" * 2_000_000)
    c = client.get("/api/training").json()["copies"]
    assert c["n"] == 1 and c["mb"] == 2.0 and c["days"] == 30
    assert client.delete("/api/copies").json()["n"] == 0
    assert not (tmp_path / "t.sqlite.schema4.bak").exists()
