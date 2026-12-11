"""arXiv fetching: parsing, rate-limited GET with retries, ranges, latest announcement (no network)."""
import urllib.error
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import pytest

from zenith_papers import db, fetch

ENTRY = """<entry xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
    <id>http://arxiv.org/abs/{id}v2</id>
    <title>Hidden priors in
      strong-lensing likelihoods</title>
    <updated>2026-12-02T10:00:00Z</updated>
    <summary>  Context. Something
    about lenses.  </summary>
    <category term="astro-ph.CO"/><category term="gr-qc"/>
    <published>2026-12-01T23:43:59Z</published>
    <arxiv:comment>17 pages</arxiv:comment>
    <arxiv:doi>10.1000/XYZ</arxiv:doi>
    <arxiv:primary_category term="astro-ph.CO"/>
    <author><name>Marco Lombardi</name></author>
    <author><name>A. N. Other</name></author>
  </entry>"""

FEED = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>{total}</opensearch:totalResults>{entries}</feed>"""

RSS = """<rss xmlns:arxiv="http://arxiv.org/schemas/atom"><channel>
  <pubDate>Thu, 03 Dec 2026 00:30:00 -0500</pubDate>
  <item><link>https://arxiv.org/abs/2612.00001</link><arxiv:announce_type>new</arxiv:announce_type></item>
  <item><link>https://arxiv.org/abs/2612.00002</link><arxiv:announce_type>cross</arxiv:announce_type></item>
  <item><link>https://arxiv.org/abs/2611.00009</link><arxiv:announce_type>replace</arxiv:announce_type></item>
  <item><link>https://arxiv.org/abs/2612.00001</link><arxiv:announce_type>new</arxiv:announce_type></item>
</channel></rss>"""

CFG = {"arxiv": {"categories": ["astro-ph*"], "delay_seconds": 0,
                 "page_size": 2, "user_agent": "zenith-papers-test"}}


def entry(pid="2612.02902"):
    return ENTRY.format(id=pid)


def parsed(pid="2612.02902"):
    return fetch.parse_entry(ET.fromstring(entry(pid)))


def test_parse_entry():
    p = parsed()
    assert p["id"] == p["arxiv_id"] == "2612.02902"
    assert p["version"] == "v2"
    assert p["title"] == "Hidden priors in strong-lensing likelihoods"
    assert p["abstract"] == "Context. Something about lenses."
    assert p["authors"] == ["Marco Lombardi", "A. N. Other"]
    assert p["categories"] == ["astro-ph.CO", "gr-qc"]
    assert p["primary_category"] == "astro-ph.CO"
    assert p["year"] == 2026 and p["comments"] == "17 pages"
    assert p["announced"] == "2026-12-03"           # Tue 23:43 UTC = after the cutoff -> Thu listing


def test_split_ids():
    assert fetch.split_id("http://arxiv.org/abs/astro-ph/0601001v3") == ("astro-ph/0601001", "v3")
    assert fetch.split_id("http://arxiv.org/abs/2612.02902") == ("2612.02902", "")


def test_cat_query_matches_cross_lists():
    assert fetch._cat_query({"arxiv": {"categories": ["astro-ph*"]}}) == "(cat:astro-ph*)"
    assert fetch._cat_query({"arxiv": {"categories": ["astro-ph.SR", "gr-qc"]}}) == "(cat:astro-ph.SR OR cat:gr-qc)"


def test_get_retries_transient_errors(monkeypatch):
    calls = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"ok"

    def urlopen(req, timeout):
        calls.append(req.get_header("User-agent"))
        if len(calls) < 3:
            raise urllib.error.URLError("down")
        return Resp()
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    assert fetch._get("http://x", CFG) == b"ok"
    assert calls == ["zenith-papers-test"] * 3                 # descriptive User-Agent on every request

    calls.clear()
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout: (_ for _ in ()).throw(
        urllib.error.URLError("down")))
    with pytest.raises(urllib.error.URLError):
        fetch._get("http://x", CFG, retries=2)


def test_api_pages_follow_paging(monkeypatch):
    pages = [FEED.format(total=3, entries=entry("2612.00001") + entry("2612.00002")),
             FEED.format(total=3, entries=entry("2612.00003"))]
    seen = []
    monkeypatch.setattr(fetch, "_get", lambda url, cfg: seen.append(url) or pages[len(seen) - 1].encode())
    progress = []
    ids = [p["id"] for p in fetch._api_pages({"search_query": "x"}, CFG, lambda d, t: progress.append((d, t)))]
    assert ids == ["2612.00001", "2612.00002", "2612.00003"]
    assert "start=0" in seen[0] and "start=2" in seen[1]
    assert progress == [(2, 3), (3, 3)]


def test_api_pages_gives_up_on_repeated_empty_page(monkeypatch):
    monkeypatch.setattr(fetch, "_get", lambda url, cfg: FEED.format(total=5, entries="").encode())
    with pytest.raises(RuntimeError, match="empty page"):
        list(fetch._api_pages({"search_query": "x"}, CFG))


def test_fetch_range_stores_and_skips_complete_days(con, monkeypatch):
    calls = []
    day = date.today() - timedelta(days=30)
    p = parsed() | {"published": f"{day.isoformat()}T10:00:00Z"}
    monkeypatch.setattr(fetch, "_api_pages", lambda q, cfg, progress=None: calls.append(q) or iter([p]))
    assert fetch.fetch_range(con, CFG, day, day) == 1
    assert db.get_paper(con, "2612.02902")["title"].startswith("Hidden priors")
    assert con.execute("SELECT n_papers FROM fetched_days WHERE day = ?", (day.isoformat(),)).fetchone()[0] == 1
    assert fetch.fetch_range(con, CFG, day, day) == 0     # complete: no new query
    assert len(calls) == 1
    assert "submittedDate:[" in calls[0]["search_query"] and "cat:astro-ph*" in calls[0]["search_query"]


def test_fetch_range_refetches_recent_incomplete_days(con, monkeypatch):
    calls = []
    monkeypatch.setattr(fetch, "_api_pages", lambda q, cfg, progress=None: calls.append(q) or iter([]))
    today = fetch.today_utc()
    fetch.fetch_range(con, CFG, today, today)
    con.execute("UPDATE fetched_days SET fetched_at = '2000-01-01T00:00:00+00:00'")   # fetched long ago
    fetch.fetch_range(con, CFG, today, today)
    assert len(calls) == 2


def test_latest_announcement(con, monkeypatch):
    monkeypatch.setattr(fetch, "_get", lambda url, cfg: RSS.encode())
    ann, ids = fetch.latest_announcement_ids(CFG)
    assert ann == date(2026, 12, 3)
    assert ids == ["2612.00001", "2612.00002"]          # new + cross, deduplicated, no replacements

    fetched = []

    def fake_ids(con, cfg, ids, progress=None):
        fetched.extend(ids)
        for i in ids:
            db.upsert_paper(con, parsed(i))
        return set(ids)
    monkeypatch.setattr(fetch, "fetch_ids", fake_ids)
    db.upsert_paper(con, parsed("2612.00002"))           # already stored: not fetched again
    fetch.fetch_latest(con, CFG)
    assert fetched == ["2612.00001"]
    # the RSS date is authoritative for the announcement date
    assert {db.get_paper(con, i)["announced"] for i in ids} == {"2026-12-03"}


def test_fetch_ids_in_chunks(con, monkeypatch):
    queries = []
    monkeypatch.setattr(fetch, "_api_pages", lambda q, cfg, progress=None: queries.append(q) or
                        iter(parsed(i) for i in q["id_list"].split(",")[:1]))
    ids = [f"2612.{k:05d}" for k in range(150)]
    found = fetch.fetch_ids(con, CFG, ids + ids[:3])      # duplicates are dropped
    assert len(queries) == 2 and len(queries[0]["id_list"].split(",")) == 100
    assert found == {"2612.00000", "2612.00100"}


def test_rss_feeds_from_categories():
    assert fetch.rss_feeds(["astro-ph*"]) == ["astro-ph"]
    assert fetch.rss_feeds(["astro-ph.GA", "astro-ph.SR", "gr-qc"]) == ["astro-ph.GA", "astro-ph.SR", "gr-qc"]
    assert fetch.rss_feeds(["astro-ph.GA", "astro-ph*"]) == ["astro-ph"]          # the archive covers it


def test_in_categories():
    assert fetch.in_categories(["gr-qc", "astro-ph.HE"], ["astro-ph*"])
    assert fetch.in_categories(["astro-ph.GA"], ["astro-ph.GA", "gr-qc"])
    assert not fetch.in_categories(["astro-ph.CO"], ["astro-ph.GA"])
    assert not fetch.in_categories([], ["astro-ph*"])


def _http_error(code, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("http://x", code, "refused", headers, None)


def test_get_waits_when_arxiv_is_busy(monkeypatch):
    """429/503: more attempts, further apart (or as long as arXiv asks), announced to the waiting job."""
    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"ok"

    answers = [_http_error(429), _http_error(503, retry_after=7), _http_error(429, retry_after=99999)]
    sleeps, said = [], []

    def urlopen(req, timeout):
        if answers:
            raise answers.pop(0)
        return Resp()
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(fetch.time, "sleep", sleeps.append)
    with fetch.report_waits(said.append):
        assert fetch._get("http://x", CFG) == b"ok"
    assert sleeps == [fetch.BUSY_WAITS[0], 7, fetch.MAX_RETRY_AFTER]
    assert said[0] == f"arXiv is busy; trying again in {fetch.BUSY_WAITS[0]} s"
    assert said[1] == f"arXiv is busy; trying again (attempt 2 of {len(fetch.BUSY_WAITS) + 1})"

    calls = []
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout: calls.append(1) or (_ for _ in ()).throw(
        _http_error(429)))
    with pytest.raises(urllib.error.HTTPError):
        fetch._get("http://x", CFG)
    assert len(calls) == len(fetch.BUSY_WAITS) + 1


def test_get_does_not_retry_client_errors(monkeypatch):
    calls = []
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout: calls.append(1) or (_ for _ in ()).throw(
        _http_error(400)))
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    with pytest.raises(urllib.error.HTTPError):
        fetch._get("http://x", CFG)
    assert len(calls) == 1
