"""FastAPI backend: JSON API + static UI (web/).

The data folder comes from paths.data_dir() (ZENITH_DATA_DIR, set by `zenith-papers app`); the user's settings are
read from the database when the server starts and after each change.
"""
import json
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (__version__, authors, backup, bibfiles, config, db, embed, fetch, imports, jobs, learn, logs,
               paths, quality, ranker, schedule, updates)

log = logging.getLogger(__name__)

CFG = config.load()                                # paths only: no database is opened on import
WEB = Path(__file__).with_name("web")
MODEL_FILE = learn.model_path(CFG["data"]["db"])   # test mode has its own model file


@asynccontextmanager
async def lifespan(app):
    c = con()
    config.apply(CFG, c)
    embed.configure(CFG)
    db.delete_copies(CFG["data"]["db"], older_than_days=db.COPY_DAYS)   # the database opened: old copies can go
    db.delete_unrated_lists(c)
    db.compact(c)
    yield


app = FastAPI(title="Zenith", lifespan=lifespan)


@app.middleware("http")
async def no_stale_pages(request, call_next):
    """Browsers otherwise reuse old copies of the pages and scripts for hours after an update."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


def con():
    return db.connect(CFG["data"]["db"])


# ---------------------------------------------------------------- payloads

def item_payload(c, pid, position=None, score=None, why=None, explore=0, list_id=None):
    p = db.get_paper(c, pid)
    vote = c.execute("SELECT id, vote FROM votes WHERE paper_id = ? AND undone_at IS NULL "
                     "ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    opened = c.execute("SELECT 1 FROM opens WHERE paper_id = ? AND undone_at IS NULL", (pid,)).fetchone()
    lib = [r[0] for r in c.execute("SELECT DISTINCT source FROM active_library WHERE paper_id = ?", (pid,))]
    return {
        "position": position, "id": pid, "title": p["title"], "authors": p["authors"],
        "abstract": p["abstract"], "categories": p["categories"],
        "primary_category": p["primary_category"], "announced": p["announced"],
        "published": p["published"], "comments": p["comments"], "journal_ref": p["journal_ref"],
        "doi": p["doi"], "is_arxiv": bool(p["arxiv_id"]),
        "score": score, "why": why or {}, "explore": bool(explore),
        "vote": vote["vote"] if vote else None, "vote_id": vote["id"] if vote else None,
        "opened": bool(opened), "library": lib,
    }


def list_payload(c, list_id, extra=None):
    L = c.execute("SELECT * FROM lists WHERE id = ?", (list_id,)).fetchone()
    if not L:
        raise HTTPException(404, "no such list")
    meta = c.execute("SELECT value FROM list_meta WHERE list_id = ?", (list_id,)).fetchone()
    whys = json.loads(meta[0]) if meta and meta[0] else {}
    min_n = ranker.known_author_min(authors.library_counts(c)[0])     # as now, not as when the list was made
    for why in whys.values():
        if why.get("author", {}).get("n", 0) < min_n:
            why.pop("author", None)
    items = [item_payload(c, r["paper_id"], r["position"], r["score"], whys.get(r["paper_id"]), r["explore"])
             for r in c.execute("SELECT * FROM list_items WHERE list_id = ? ORDER BY position", (list_id,))]
    viewed = {r[0] for r in c.execute("SELECT DISTINCT position FROM views WHERE list_id = ?", (list_id,))}
    return {"list": dict(L), "items": items, "viewed_positions": sorted(viewed), **(extra or {})}


def create_list(c, kind, scored, date_from=None, date_to=None, query=None, explore_every=0,
                order=None, explored=None, version=None):
    """Store a ranked list. `order` (+ `explored` {pid: original rank}) overrides sorting by score."""
    cur = c.execute("INSERT INTO lists (created_at, kind, date_from, date_to, query, model) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (db.now(), kind, date_from, date_to, query, version or ranker.MODEL_VERSION))
    lid = cur.lastrowid
    if order is None:
        order = sorted(scored, key=lambda pid: -scored[pid]["score"])
        order, explored = ranker.add_exploration(order, explore_every, seed=lid)
    explored = explored or {}
    whys = {}
    for pid in order:
        whys[pid] = dict(scored[pid]["why"])
        if pid in explored and "explore_from" not in whys[pid]:
            whys[pid]["explore_from"] = explored[pid]
            whys[pid]["of"] = len(order)
    c.executemany("INSERT INTO list_items (list_id, position, paper_id, score, explore) VALUES (?, ?, ?, ?, ?)",
                  [(lid, k, pid, scored[pid]["score"], int(pid in explored)) for k, pid in enumerate(order)])
    c.execute("INSERT INTO list_meta VALUES (?, ?)", (lid, json.dumps(whys, ensure_ascii=False)))
    c.commit()
    return lid


def current_model(c, progress=jobs.no_progress):
    """The learned model, retrained first if votes/stars or the embedding models changed since it was
    trained. None while there are no votes (cold-start ranking)."""
    model = learn.load_model(MODEL_FILE)
    try:
        stale = not learn.is_current(model, c, embed.active_models(CFG), CFG)
    except Exception:
        stale = True
    if stale:
        progress("Training the model on your ratings")
        if learn.train(c, MODEL_FILE, CFG, log=lambda *a: None) is None:
            return None
        model = learn.load_model(MODEL_FILE)
    return model


# ---------------------------------------------------------------- API

@app.get("/api/options")
def options():
    c = con()
    out = []
    for d in schedule.recent_listings(7):
        n = c.execute("SELECT COUNT(*) FROM papers WHERE origin = 'arxiv' AND announced = ?",
                      (d.isoformat(),)).fetchone()[0]
        out.append({"date": d.isoformat(), "weekday": d.strftime("%a"), "n_papers": n})
    last = c.execute("SELECT id, kind, date_from, date_to, query, created_at FROM lists "
                     "WHERE kind = 'daily' ORDER BY id DESC LIMIT 1").fetchone()
    # A new user (no list, no library yet) is sent to the welcome page.
    fresh = not c.execute("SELECT 1 FROM lists LIMIT 1").fetchone() and \
        not c.execute("SELECT 1 FROM imports LIMIT 1").fetchone()
    return {"listings": out, "last_list": dict(last) if last else None, "test_mode": CFG["test_mode"],
            "version": __version__, "fresh": fresh, "categories": CFG["arxiv"]["categories"]}


@app.get("/api/update")
def update():
    """A newer Zenith on GitHub Releases, if any (checked at most once a day; never in test mode)."""
    if not CFG["app"]["check_updates"] or CFG["test_mode"]:
        return {"current": __version__, "newer": None}
    return {"current": __version__, "newer": updates.newer_release(__version__)}


class NewList(BaseModel):
    last: int | None = None          # last N listings
    date_from: str | None = None     # or a range of listing dates (inclusive)
    date_to: str | None = None
    include_seen: bool = False


BACKGROUND = ("models", "embed")         # jobs that run on their own, without a page waiting for them


def embed_new(c, progress=jobs.no_progress, ids=()):
    """Compute the missing embeddings of `ids`, the library and the lists (new papers, or all after
    restoring a backup without them); bge first, which search and keywords need. While another job is
    computing embeddings, wait for it and show its progress."""
    while not ranker._lock.acquire(timeout=0.5):
        other = [j for j in jobs.running() if j.kind in BACKGROUND and j.progress != progress]
        if other:
            progress(other[0].stage, other[0].done, other[0].total, other[0].unit)
    try:
        names = sorted(embed.active_models(CFG), key=lambda name: name != "bge")
        embed.embed_missing(c, names, chunk=64, progress=progress, ids=ids)
    finally:
        ranker._lock.release()


def start_background_work():
    """When language models in use are not downloaded yet (first start, new model files): download them in
    the background, then compute the missing embeddings of the library and the lists, so the next list
    waits for less. Returns the job, or None if all models are there."""
    if not any(embed.missing_files(name) for name in embed.active_models(CFG)):
        return None
    return jobs.start("models", prepare_models)


def prepare_models(job):
    for name in ("bge", "specter2"):
        if name in embed.active_models(CFG):    # asked each time: the welcome page may switch SPECTER2 off
            embed.ensure_files(name, lambda mb, total: job.progress(f"Downloading the {name} model", mb, total,
                                                                    unit="MB"))
    embed_new(con(), job.progress)


@app.post("/api/lists")
def new_list(req: NewList):
    return make_list(req)


@app.post("/api/jobs/list")
def new_list_job(req: NewList):
    """Start preparing a list; while one is being prepared, that one is followed instead."""
    busy = jobs.running("list")
    return {"job": busy[0].id if busy else jobs.start("list", lambda job: make_list(req, job.progress)).id}


def make_list(req, progress=jobs.no_progress):
    c = con()
    if req.last:
        listings = schedule.recent_listings(req.last)
    elif req.date_from and req.date_to:
        d0, d1 = date.fromisoformat(req.date_from), date.fromisoformat(req.date_to)
        listings = [d0 + timedelta(n) for n in range((d1 - d0).days + 1)
                    if (d0 + timedelta(n)).weekday() < 5]
        now = datetime.now(timezone.utc)
        listings = [d for d in listings if schedule.announced_at(d) <= now]
    else:
        raise HTTPException(400, "give `last` or `date_from` + `date_to`")
    if not listings:
        raise HTTPException(400, "no announcements in that range")

    warnings = []
    try:
        with fetch.report_waits(progress):
            latest, announced = schedule.recent_listings(1)[0], None
            if latest in listings:
                progress("Fetching the latest announcement from arXiv")
                announced, _ = fetch.fetch_latest(
                    c, CFG, progress=lambda d, t: progress("Fetching the latest announcement from arXiv", d, t))
            # the RSS feed lists the latest announcement exactly; the others are found by submission date
            rest = [d for d in listings if d != announced]
            if rest:
                lo = min(rest) - timedelta(days=7)
                hi = min(max(rest), fetch.today_utc())
                progress("Fetching papers from arXiv")
                fetch.fetch_range(c, CFG, lo, hi, progress=lambda d, t: progress("Fetching papers from arXiv", d, t))
            db.merge_doi_duplicates(c)
    except Exception as e:
        # without them the list would hold only the papers already in the database
        if getattr(e, "code", None) in fetch.BUSY:
            raise HTTPException(503, f"arXiv refuses requests from your network for now ({e}). Please try "
                                     "again later.")
        raise HTTPException(502, f"Could not download the papers from arXiv ({e}). Check your internet "
                                 "connection and try again; if arXiv is busy, try again in a few minutes.")

    days = [d.isoformat() for d in listings]
    q = ",".join("?" * len(days))
    cats = CFG["arxiv"]["categories"]
    ids = [pid for pid, pc in c.execute(
        f"SELECT id, categories FROM papers WHERE origin = 'arxiv' AND announced IN ({q})", days)
        if fetch.in_categories(json.loads(pc or "[]"), cats)]
    hidden = 0
    if not req.include_seen and ids:
        # "seen" = voted on or starred; papers only displayed (skipped, tab closed) come back
        seen = {r[0] for r in c.execute("SELECT paper_id FROM votes WHERE undone_at IS NULL UNION "
                                        "SELECT paper_id FROM opens WHERE undone_at IS NULL")}
        hidden = sum(i in seen for i in ids)
        ids = [i for i in ids if i not in seen]
    if not ids:
        return {"list": None, "items": [], "hidden_seen": hidden, "warnings": warnings,
                "listings": days}
    try:
        embed_new(c, progress, ids)
        model = current_model(c, progress)
    except Exception as e:
        model = None
        log.exception("no learned model for the list")
        warnings.append(f"learned model unavailable ({e}); using the cold-start ranking")
    progress("Ranking", 0, len(ids))
    scored = ranker.score(c, ids, model, embed.active_models(CFG))
    lid = create_list(c, "daily", scored, min(days), max(days),
                      explore_every=CFG.get("ranking", {}).get("explore_every", 10),
                      version=model.version if model else ranker.MODEL_VERSION)
    log.info("list %d: %d papers of %s – %s", lid, len(ids), min(days), max(days))
    db.delete_unrated_lists(c)                 # the lists left without a rating for this one
    db.compact(c)
    return list_payload(c, lid, {"hidden_seen": hidden, "warnings": warnings, "listings": days})


@app.get("/api/lists/{list_id}")
def get_list(list_id: int):
    return list_payload(con(), list_id)


class Search(BaseModel):
    query: str
    list_id: int                     # search within this list


@app.post("/api/search")
def search(req: Search):
    c = con()
    rows = c.execute("SELECT paper_id, score, explore FROM list_items WHERE list_id = ? ORDER BY position",
                     (req.list_id,)).fetchall()
    if not rows:
        raise HTTPException(404, "no such list")
    ids = [r["paper_id"] for r in rows]
    matches = ranker.search(c, req.query, ids)
    if not matches:
        return {"list": None, "items": [], "n_searched": len(ids)}
    # Search filters the list but keeps its (interest) order. The ranking "why" is kept and the kind of
    # match is added to it.
    meta = c.execute("SELECT value FROM list_meta WHERE list_id = ?", (req.list_id,)).fetchone()
    parent_why = json.loads(meta[0]) if meta and meta[0] else {}
    order = [pid for pid in ids if pid in matches]
    scored = {r["paper_id"]: {"score": r["score"],
                              "why": {**parent_why.get(r["paper_id"], {}), **matches[r["paper_id"]]["why"]}}
              for r in rows if r["paper_id"] in matches}
    explored = {r["paper_id"]: parent_why.get(r["paper_id"], {}).get("explore_from", 0)
                for r in rows if r["paper_id"] in matches and r["explore"]}
    parent = c.execute("SELECT date_from, date_to FROM lists WHERE id = ?", (req.list_id,)).fetchone()
    lid = create_list(c, "search", scored, parent["date_from"], parent["date_to"], query=req.query,
                      order=order, explored=explored)
    return list_payload(c, lid, {"n_searched": len(ids)})


class View(BaseModel):
    list_id: int
    paper_id: str
    position: int
    dwell_ms: int | None = None


@app.post("/api/view")
def view(v: View):
    c = con()
    c.execute("INSERT INTO views (list_id, paper_id, position, shown_at, dwell_ms) VALUES (?, ?, ?, ?, ?)",
              (v.list_id, v.paper_id, v.position, db.now(), v.dwell_ms))
    c.commit()
    return {"ok": True}


class Vote(BaseModel):
    list_id: int | None = None
    paper_id: str
    position: int | None = None
    vote: int


VOTES = (1, 2, 3)   # not for me, neutral, interesting; the top tier ("to read") is the star


@app.post("/api/vote")
def vote(v: Vote):
    """Rate a paper. Tiers exclude each other: a vote replaces the paper's earlier vote and its star."""
    if v.vote not in VOTES:
        raise HTTPException(400, "vote must be 1, 2 or 3 (to read = star)")
    c = con()
    stamp = db.now()
    c.execute("UPDATE votes SET undone_at = ? WHERE paper_id = ? AND undone_at IS NULL", (stamp, v.paper_id))
    c.execute("UPDATE opens SET undone_at = ? WHERE paper_id = ? AND undone_at IS NULL", (stamp, v.paper_id))
    cur = c.execute("INSERT INTO votes (list_id, paper_id, position, vote, created_at) VALUES (?, ?, ?, ?, ?)",
                    (v.list_id, v.paper_id, v.position, v.vote, stamp))
    c.commit()
    return {"vote_id": cur.lastrowid}


@app.post("/api/vote/{vote_id}/undo")
def undo_vote(vote_id: int):
    c = con()
    c.execute("UPDATE votes SET undone_at = ? WHERE id = ? AND undone_at IS NULL", (db.now(), vote_id))
    c.commit()
    return {"ok": True}


class Open(BaseModel):
    paper_id: str
    list_id: int | None = None
    kind: str = "star"


@app.post("/api/open")
def open_paper(o: Open):
    """Star a paper ("to read"). Its vote, if any, is kept underneath: it counts again if the star is removed."""
    c = con()
    # re-opening an already opened paper is not a new signal
    if not c.execute("SELECT 1 FROM opens WHERE paper_id = ? AND undone_at IS NULL", (o.paper_id,)).fetchone():
        c.execute("INSERT INTO opens (paper_id, list_id, kind, created_at) VALUES (?, ?, ?, ?)",
                  (o.paper_id, o.list_id, o.kind, db.now()))
        c.commit()
    return {"ok": True}


@app.post("/api/unopen/{paper_id:path}")
def unopen(paper_id: str):
    c = con()
    c.execute("UPDATE opens SET undone_at = ? WHERE paper_id = ? AND undone_at IS NULL", (db.now(), paper_id))
    c.commit()
    return {"ok": True}


@app.get("/api/reading")
def reading(archived: bool = False):
    """Starred papers. archived=False: still to read; archived=True: marked as read."""
    c = con()
    cond = "archived_at IS NOT NULL" if archived else "archived_at IS NULL"
    rows = c.execute(f"SELECT paper_id, MAX(created_at) AS t, MAX(archived_at) AS a FROM opens "
                     f"WHERE undone_at IS NULL AND {cond} GROUP BY paper_id ORDER BY t DESC").fetchall()
    n_other = c.execute(f"SELECT COUNT(DISTINCT paper_id) FROM opens WHERE undone_at IS NULL "
                        f"AND NOT ({cond})").fetchone()[0]
    return {"items": [dict(item_payload(c, r["paper_id"]), opened_at=r["t"], archived_at=r["a"])
                      for r in rows], "n_other": n_other}


class PaperIds(BaseModel):
    paper_ids: list[str]
    undo: bool = False


@app.post("/api/reading/archive")
def archive(req: PaperIds):
    """Mark as read (hide from the reading list). The star stays a training signal."""
    c = con()
    c.executemany("UPDATE opens SET archived_at = ? WHERE paper_id = ? AND undone_at IS NULL",
                  [(None if req.undo else db.now(), pid) for pid in req.paper_ids])
    c.commit()
    return {"ok": True}


@app.post("/api/reading/unstar")
def unstar(req: PaperIds):
    """Remove the star: the paper leaves the reading list and is no longer a training signal."""
    c = con()
    c.executemany("UPDATE opens SET undone_at = ? WHERE paper_id = ? AND undone_at IS NULL",
                  [(db.now(), pid) for pid in req.paper_ids])
    c.commit()
    return {"ok": True}


# One row per rated paper: its active vote, or its star if it has no vote (star-only = "to read" via key 4).
RATINGS = """
    SELECT v.id AS vote_id, v.paper_id, v.list_id, v.position, v.vote, v.created_at FROM votes v
    WHERE v.undone_at IS NULL
    UNION ALL
    SELECT NULL, o.paper_id, o.list_id,
           (SELECT position FROM list_items li WHERE li.list_id = o.list_id AND li.paper_id = o.paper_id),
           NULL, MIN(o.created_at) FROM opens o
    WHERE o.undone_at IS NULL AND o.paper_id NOT IN (SELECT paper_id FROM votes WHERE undone_at IS NULL)
    GROUP BY o.paper_id
"""


@app.get("/api/history")
def history(offset: int = 0, limit: int = 50, q: str = "", tier: int | None = None):
    """Rated papers, newest first, optionally filtered by text or tier (1–3 = vote, 4 = to read)."""
    c = con()
    where, args = ["1"], []
    star = "r.paper_id IN (SELECT paper_id FROM opens WHERE undone_at IS NULL)"
    if tier == learn.STAR:
        where.append(star)
    elif tier:
        where += ["r.vote = ?", f"NOT {star}"]
        args.append(tier)
    for w in ranker._words(q):
        where.append("(LOWER(p.title) LIKE ? OR LOWER(p.authors) LIKE ? OR p.id LIKE ?)")
        args += [f"%{w}%"] * 3
    sql = (f"FROM ({RATINGS}) r JOIN papers p ON p.id = r.paper_id LEFT JOIN lists l ON l.id = r.list_id "
           f"WHERE {' AND '.join(where)}")
    total = c.execute(f"SELECT COUNT(*) {sql}", args).fetchone()[0]
    rows = c.execute(f"SELECT r.vote_id, r.paper_id, r.list_id, r.position, r.vote, r.created_at, "
                     f"l.kind, l.query, l.date_from, l.date_to {sql} ORDER BY r.created_at DESC LIMIT ? OFFSET ?",
                     args + [limit, offset]).fetchall()
    stars = {r[0] for r in c.execute("SELECT paper_id FROM opens WHERE undone_at IS NULL")}
    excluded = excluded_papers(c)
    items = []
    for r in rows:
        p = db.get_paper(c, r["paper_id"])
        items.append({"vote_id": r["vote_id"], "id": r["paper_id"], "title": p["title"],
                      "authors": p["authors"], "is_arxiv": bool(p["arxiv_id"]), "doi": p["doi"],
                      "announced": p["announced"], "list_id": r["list_id"], "position": r["position"],
                      "vote": r["vote"], "voted_at": r["created_at"], "kind": r["kind"],
                      "query": r["query"], "date_from": r["date_from"], "date_to": r["date_to"],
                      "opened": r["paper_id"] in stars, "excluded": r["paper_id"] in excluded})
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@app.get("/api/stats")
def stats():
    """How well the ranking did, list by list: where did the papers you rated end up?"""
    c = con()
    stars = {r[0] for r in c.execute("SELECT paper_id FROM opens WHERE undone_at IS NULL")}
    lab = learn.labels(c, include_excluded=True)   # the same tier per paper and list as used for training
    lists = []
    for L in c.execute("SELECT * FROM lists WHERE kind = 'daily' ORDER BY id").fetchall():
        tier = {pid: t for pid, (t, _) in lab.get(L["id"], {}).items()}
        if not tier:
            continue
        items = c.execute("SELECT paper_id, position, score, explore FROM list_items WHERE list_id = ? "
                          "ORDER BY position", (L["id"],)).fetchall()
        viewed, last = c.execute("SELECT COUNT(DISTINCT position), MAX(position) FROM views WHERE list_id = ?",
                                 (L["id"],)).fetchone()
        star_ranks = sorted(rank + 1 for rank, r in enumerate(model_order(items))
                            if tier.get(r["paper_id"]) == learn.STAR)
        lists.append({
            "id": L["id"], "created_at": L["created_at"], "date_from": L["date_from"],
            "date_to": L["date_to"], "model": L["model"], "n": len(items), "viewed": viewed,
            "viewed_to": 0 if last is None else last + 1,         # positions 0 .. viewed_to - 1 were reached
            "voted": len(tier), "rated": rated_of(items, tier), "star_ranks": star_ranks,
            "star_depths": [(k - 1) / len(items) for k in star_ranks],
            "star_pos": [r["position"] for r in items if tier.get(r["paper_id"]) == learn.STAR],
            "vote_pos": {v: [r["position"] for r in items if tier.get(r["paper_id"]) == v] for v in VOTES},
            "explore_votes": {v: sum(r["explore"] and tier.get(r["paper_id"]) == v for r in items)
                              for v in (*VOTES, learn.STAR)},
        })
    quality.add_measures(lists)
    for l in lists:
        del l["rated"], l["star_depths"]
    votes = {r[0]: r[1] for r in c.execute("SELECT paper_id, vote FROM votes WHERE undone_at IS NULL")}
    model = learn.load_model(MODEL_FILE)
    per_day = c.execute("SELECT substr(created_at, 1, 10) AS d, COUNT(*) FROM votes "
                        "WHERE undone_at IS NULL GROUP BY d ORDER BY d").fetchall()
    lib = dict(c.execute("SELECT source, COUNT(DISTINCT paper_id) FROM active_library GROUP BY source").fetchall())
    return {"lists": lists, "window": quality.WINDOW, "model": model.meta if model else None,
            "model_version": model.version if model else None,
            "totals": {"votes": len(votes), "stars": len(stars),
                       "votes_by_value": {v: sum(x == v and p not in stars for p, x in votes.items())
                                          for v in VOTES},
                       "papers": c.execute("SELECT COUNT(*) FROM papers WHERE origin = 'arxiv'").fetchone()[0],
                       "library": lib},
            "votes_per_day": [{"date": d, "n": n} for d, n in per_day],
            "tastes": tastes(c, lab), "time": sorting_time(c)}


def rated_of(items, tier):
    """[(position, tier)] of the rated papers of a list, for the pairs in the right order. Exploration
    papers are left out (their place is drawn at random)."""
    return [(r["position"], tier[r["paper_id"]]) for r in items if not r["explore"] and r["paper_id"] in tier]


def model_order(items):
    """The items of a list as the model ranked them (by score): an exploration paper at its own rank."""
    return sorted(items, key=lambda r: (-(r["score"] if r["score"] is not None else -1e9), r["position"]))


MAX_AUTHORS = 15                         # bigger collaborations say little about whom you like to read


def tastes(c, lab):
    """What you like: per primary category and per author, papers rated / liked (interesting or to read)
    / to read. Authors: of liked papers with at most MAX_AUTHORS authors, by normalised name."""
    tier = {}
    for per_list in lab.values():
        for pid, (t, _) in per_list.items():
            tier[pid] = max(t, tier.get(pid, 0))
    cats, names = {}, {}
    rows = []
    ids = list(tier)
    for k in range(0, len(ids), 900):
        part = ids[k:k + 900]
        rows += c.execute(f"SELECT id, primary_category, authors FROM papers WHERE id IN ({','.join('?' * len(part))})",
                          part).fetchall()
    for r in rows:
        t = tier[r["id"]]
        cat = cats.setdefault(r["primary_category"] or "other", {"rated": 0, "liked": 0, "stars": 0})
        cat["rated"] += 1
        cat["liked"] += t >= 3
        cat["stars"] += t == learn.STAR
        au = json.loads(r["authors"] or "[]")
        if t >= 3 and len(au) <= MAX_AUTHORS:
            for a in au:
                e = names.setdefault(authors.norm(a), {"name": a, "liked": 0, "stars": 0})
                e["liked"] += 1
                e["stars"] += t == learn.STAR
    top = sorted((e for e in names.values() if e["liked"] >= 2), key=lambda e: (-e["liked"], -e["stars"]))
    return {"categories": [{"category": k, **v} for k, v in sorted(cats.items(), key=lambda kv: -kv[1]["rated"])],
            "authors": top[:10]}


DWELL_CAP_MS = 120_000                    # a paper left on screen longer counts as two minutes


def sorting_time(c):
    """Seconds spent on papers: total (each view capped at DWELL_CAP_MS) and the median per view."""
    d = [r[0] for r in c.execute("SELECT dwell_ms FROM views WHERE dwell_ms IS NOT NULL ORDER BY dwell_ms")]
    return {"seconds": sum(min(x, DWELL_CAP_MS) for x in d) / 1000, "median_seconds": d[len(d) // 2] / 1000 if d else None,
            "views": len(d)}


# ---------------------------------------------------------------- training data

def excluded_papers(c):
    """Rated papers whose rating is not used for training (excluded themselves, or in an excluded list)."""
    used = {pid for d in learn.labels(c).values() for pid in d}
    return {pid for d in learn.labels(c, include_excluded=True).values() for pid in d} - used


@app.get("/api/training")
def training():
    """What the model learns from: lists with ratings, library imports, the current model."""
    c = con()
    lab = learn.labels(c, include_excluded=True)
    used = learn.labels(c)
    lists = []
    for lid, items in lab.items():
        L = c.execute("SELECT * FROM lists WHERE id = ?", (lid,)).fetchone()
        tiers = [t for t, _ in items.values()]
        lists.append({"id": lid, "kind": L["kind"], "query": L["query"], "date_from": L["date_from"],
                      "date_to": L["date_to"], "created_at": L["created_at"], "excluded_at": L["excluded_at"],
                      "n_rated": len(items), "n_used": len(used.get(lid, {})),
                      "tiers": {t: tiers.count(t) for t in (*VOTES, learn.STAR)}})
    lists.sort(key=lambda x: x["created_at"], reverse=True)
    imps = [dict(r) | {"n_active": c.execute(
                "SELECT COUNT(*) FROM library WHERE import_id = ? AND excluded_at IS NULL", (r["id"],)).fetchone()[0]}
            for r in c.execute("SELECT * FROM imports ORDER BY id DESC")]
    model = learn.load_model(MODEL_FILE)
    return {"lists": lists, "imports": imps,
            "model": model.meta | {"version": model.version} if model else None,
            "stale": not learn.is_current(model, c, embed.active_models(CFG), CFG),
            "n_pairs_now": len(learn.all_pairs(c, used)),
            "library_active": c.execute("SELECT COUNT(DISTINCT paper_id) FROM active_library").fetchone()[0],
            "backup": backup_estimate(c), "copies": copies_info()}


def copies_info():
    n, size = db.copies_size(CFG["data"]["db"])
    return {"n": n, "mb": round(size / 1e6, 1), "days": db.COPY_DAYS}


def backup_estimate(c):
    """Approximate backup sizes (MB). Measured on real data: embeddings barely compress (~0.96),
    everything else compresses to ~1/5."""
    emb, n_papers = c.execute("SELECT COALESCE(SUM(length(vec)), 0), COUNT(DISTINCT paper_id) "
                              "FROM embeddings").fetchone()
    total = c.execute("PRAGMA page_count").fetchone()[0] * c.execute("PRAGMA page_size").fetchone()[0]
    without = 0.19 * max(total - emb, 0) / 1e6
    return {"with_mb": round(without + 0.96 * emb / 1e6, 1), "without_mb": round(without, 1),
            "papers_embedded": n_papers}


class Exclude(BaseModel):
    excluded: bool


def _set_excluded(c, sql, args, excluded):
    c.execute(sql, (db.now() if excluded else None, *args))
    c.commit()
    return {"ok": True}


@app.post("/api/training/list/{list_id}")
def exclude_list(list_id: int, req: Exclude):
    return _set_excluded(con(), "UPDATE lists SET excluded_at = ? WHERE id = ?", (list_id,), req.excluded)


class Keywords(BaseModel):
    keywords: list[str]


@app.get("/api/settings")
def get_settings():
    c = con()
    return {"values": {s: CFG[s] for s in config.defaults()}, "defaults": config.defaults(),
            "changed": config.user_values(c), "data_dir": CFG["data"]["dir"],
            "models_dir": str(paths.models_dir()), "version": __version__, "device": embed.device()}


@app.put("/api/settings")
def put_settings(changes: dict[str, dict]):
    c = con()
    before, model_set = CFG["arxiv"]["categories"], embed.model_set()
    try:
        config.save(c, changes)
    except config.SettingsError as e:
        raise HTTPException(400, str(e))
    config.apply(CFG, c)
    if CFG["arxiv"]["categories"] != before:          # the days fetched so far lack the new categories
        c.execute("DELETE FROM fetched_days")
        c.commit()
    if embed.configure(CFG) != model_set and not jobs.running("models"):
        start_background_work()                       # the other set's files, and its embeddings
    return get_settings()


@app.get("/api/keywords")
def get_keywords():
    return {"keywords": db.keywords(con())}


@app.put("/api/keywords")
def put_keywords(req: Keywords):
    """Replace the keywords. They shape the ranking until there are ratings, and the explanations always."""
    return {"keywords": db.set_keywords(con(), req.keywords)}


@app.post("/api/training/list/{list_id}/delete")
def delete_list(list_id: int):
    """Delete a list and everything done in it: votes, stars (also those marked as read), views."""
    c = con()
    if c.execute("SELECT 1 FROM lists WHERE id = ?", (list_id,)).fetchone() is None:
        raise HTTPException(404, "no such list")
    db.delete_list(c, list_id)
    c.commit()
    return {"ok": True}


@app.post("/api/training/import/{import_id}")
def exclude_import(import_id: int, req: Exclude):
    return _set_excluded(con(), "UPDATE imports SET excluded_at = ? WHERE id = ?", (import_id,), req.excluded)


@app.post("/api/training/import/{import_id}/delete")
def delete_import(import_id: int):
    """Remove an import from the library (its papers stay in the database, e.g. for lists)."""
    c = con()
    c.execute("DELETE FROM library WHERE import_id = ?", (import_id,))
    c.execute("DELETE FROM imports WHERE id = ?", (import_id,))
    c.commit()
    return {"ok": True}


class ExcludeRating(BaseModel):
    paper_id: str
    excluded: bool


@app.post("/api/training/rating")
def exclude_rating(req: ExcludeRating):
    """Keep a paper's rating (vote and star) but do not train on it."""
    c = con()
    stamp = db.now() if req.excluded else None
    for t in ("votes", "opens"):
        c.execute(f"UPDATE {t} SET excluded_at = ? WHERE paper_id = ? AND undone_at IS NULL", (stamp, req.paper_id))
    c.commit()
    return {"ok": True}


@app.post("/api/train")
def train_now():
    return retrain()


@app.post("/api/jobs/train")
def train_job():
    return {"job": jobs.start("train", lambda job: retrain(job.progress)).id}


def retrain(progress=jobs.no_progress):
    c = con()
    embed_new(c, progress)
    progress("Training the model on your ratings")
    meta = learn.train(c, MODEL_FILE, CFG, log=lambda *a: None)
    if meta is None:
        MODEL_FILE.unlink(missing_ok=True)       # nothing left to learn from: back to the cold start
    else:
        log.info("model trained on %d rated papers", meta["n_votes"])
    return {"model": meta}


@app.post("/api/imports")
async def import_bibliography(request: Request, name: str = "bibliography.bib", complete: bool = True):
    """Body: the content of a .bib or .ris file. Adds it to the library as a new import."""
    text = (await request.body()).decode("utf-8-sig", errors="replace")
    return await run_in_threadpool(import_text, text, name, complete)


@app.post("/api/jobs/import")
async def import_job(request: Request, name: str = "bibliography.bib", complete: bool = True):
    text = (await request.body()).decode("utf-8-sig", errors="replace")

    def work(job):
        rep = import_text(text, name, complete, job.progress)
        # the embeddings of the new library papers, meanwhile, so the next list waits for less
        jobs.start("embed", lambda job: embed_new(con(), job.progress))
        return rep
    return {"job": jobs.start("import", work).id}


@app.get("/api/jobs")
def running_jobs():
    """The jobs still running: a page opened meanwhile shows their progress."""
    return {"jobs": [j.as_dict() for j in jobs.running()]}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: int):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "no such job (Zenith was restarted?)")
    return job.as_dict()


def import_text(text, name, complete=True, progress=jobs.no_progress):
    c = con()
    progress(f"Reading {name}")
    try:
        with fetch.report_waits(progress):
            rep = imports.import_file(c, CFG, text=text, name=name, complete=complete,
                                      progress=lambda d, t: progress("Completing the entries from arXiv", d, t))
    except bibfiles.BibTeXError as e:
        raise HTTPException(400, f"could not read {name}: {e}")
    if not rep["in_library"]:
        delete_import(rep["import_id"])
        raise HTTPException(400, f"no usable entries in {name}")
    log.info("import %s: %d papers in the library", name, rep["in_library"])
    return rep


# ---------------------------------------------------------------- backup and exports

@app.get("/api/backup")
def make_backup(embeddings: bool = True):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / backup.default_name()
        backup.export(con(), path, embeddings=embeddings)
        data = path.read_bytes()
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{path.name}"'})


@app.post("/api/restore")
async def restore_backup(request: Request):
    """Body: a .zenith backup file. Replaces all data (the current database is saved first)."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "upload.zenith"
        path.write_bytes(await request.body())
        try:
            manifest = backup.restore(path, CFG["data"]["db"], MODEL_FILE)
        except backup.BackupError as e:
            raise HTTPException(400, str(e))
    ranker._cache.clear()
    log.info("backup of %s restored", manifest.get("created"))
    return {"manifest": manifest}


@app.delete("/api/copies")
def delete_copies():
    """Delete the copies of the database saved before a format change or a restore."""
    db.delete_copies(CFG["data"]["db"])
    return copies_info()


@app.get("/api/export/reading.bib")
def export_reading(archived: bool | None = None):
    """BibTeX of the starred papers (archived=None: all; false: still to read; true: read)."""
    c = con()
    cond = "" if archived is None else (" AND archived_at IS NOT NULL" if archived else " AND archived_at IS NULL")
    ids = [r[0] for r in c.execute(f"SELECT paper_id FROM opens WHERE undone_at IS NULL{cond} "
                                   f"GROUP BY paper_id ORDER BY MIN(created_at)")]
    return Response(bibfiles.to_bibtex([db.get_paper(c, pid) for pid in ids]), media_type="text/x-bibtex",
                    headers={"Content-Disposition": 'attachment; filename="zenith-reading-list.bib"'})


TIER_NAME = {1: "not for me", 2: "neutral", 3: "interesting", learn.STAR: "to read"}


@app.get("/api/export/ratings.csv")
def export_ratings():
    import csv
    import io
    c = con()
    stars = {r[0] for r in c.execute("SELECT paper_id FROM opens WHERE undone_at IS NULL")}
    excluded = excluded_papers(c)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["paper_id", "tier", "tier_name", "rated_at", "list_id", "position", "excluded_from_training",
                "title", "authors", "url"])
    for r in c.execute(f"SELECT * FROM ({RATINGS}) ORDER BY created_at"):
        p = db.get_paper(c, r["paper_id"])
        tier = learn.STAR if r["paper_id"] in stars else r["vote"]
        url = f"https://arxiv.org/abs/{p['arxiv_id']}" if p["arxiv_id"] else (
            f"https://doi.org/{p['doi']}" if p["doi"] else "")
        w.writerow([r["paper_id"], tier, TIER_NAME[tier], r["created_at"], r["list_id"], r["position"],
                    int(r["paper_id"] in excluded), p["title"], "; ".join(p["authors"]), url])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="zenith-ratings.csv"'})


# ---------------------------------------------------------------- problem reports

class PageError(BaseModel):
    message: str
    page: str = ""


@app.post("/api/log")
def log_page_error(e: PageError):
    """An error in a page (its script), for the log."""
    log.error("in the page %s: %s", e.page[:200], e.message[:2000])
    return {"ok": True}


@app.post("/api/report")
def problem_report(e: PageError):
    """The text of a problem report (version, system, the error, the end of the log), for the user to
    edit and send: {"title", "text", "issues_url", "log"}."""
    d = embed.device()
    models = f"language models: the {d['set']} set, on the {d['device'].upper()}" + (
        f" ({d['fallback']})" if d["fallback"] else "")
    rep = logs.report(e.message, e.page, [models] + (["test mode"] if CFG["test_mode"] else []))
    return rep | {"issues_url": logs.ISSUES, "log": str(logs.path() or "")}


@app.get("/api/log")
def log_file():
    """The whole log, as text (zenith.log and the one before it)."""
    return PlainTextResponse(logs.full_text() or "(no log)")


# ---------------------------------------------------------------- static

def page(name):
    """A page, with the chosen colours (light, dark or the system's) set before anything is drawn."""
    html = (WEB / f"{name}.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace("<html", f'<html data-theme="{CFG["app"]["theme"]}"', 1))


@app.get("/")
def index():
    return page("index")


@app.get("/reading")
def reading_page():
    return page("reading")


@app.get("/history")
def history_page():
    return page("history")


@app.get("/stats")
def stats_page():
    return page("stats")


@app.get("/training")
def training_page():
    return page("training")


@app.get("/settings")
def settings_page():
    return page("settings")


@app.get("/welcome")
def welcome_page():
    return page("welcome")


app.mount("/static", StaticFiles(directory=WEB), name="static")
