"""SQLite storage.

Paper ids: the arXiv id without version (e.g. "2612.02902", "astro-ph/0601001") when known,
otherwise "doi:<doi>" or "zot:<hash>" for library items that are not on arXiv.
"""
import json
import logging
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id               TEXT PRIMARY KEY,
    arxiv_id         TEXT UNIQUE,          -- NULL for non-arXiv library items
    version          TEXT,
    title            TEXT NOT NULL,
    abstract         TEXT,
    authors          TEXT NOT NULL,        -- JSON list of "Given Family" strings, in order
    categories       TEXT,                 -- JSON list
    primary_category TEXT,
    published        TEXT,                 -- v1 submission time (UTC ISO)
    updated          TEXT,
    announced        TEXT,                 -- announcement date if known (from RSS)
    comments         TEXT,
    journal_ref      TEXT,
    doi              TEXT,
    year             INTEGER,
    origin           TEXT NOT NULL,        -- 'arxiv' | 'zotero'
    fetched_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS papers_published ON papers(published);
CREATE INDEX IF NOT EXISTS papers_doi ON papers(doi);

-- Bibliography imports (Zotero export, .bib, .ris). Each is a batch that can be excluded from training.
CREATE TABLE IF NOT EXISTS imports (
    id          INTEGER PRIMARY KEY,
    source      TEXT NOT NULL,             -- 'zotero' | 'bibtex' | 'ris'
    name        TEXT NOT NULL,             -- shown in the UI (file name by default)
    created_at  TEXT NOT NULL,
    n_items     INTEGER NOT NULL DEFAULT 0,
    excluded_at TEXT                       -- set: the whole import is ignored by ranking and training
);

-- Papers you saved elsewhere: your library (the reference for similarity and author features).
CREATE TABLE IF NOT EXISTS library (
    paper_id    TEXT NOT NULL REFERENCES papers(id),
    import_id   INTEGER NOT NULL REFERENCES imports(id),
    source      TEXT NOT NULL,             -- copy of imports.source
    date_added  TEXT,                      -- approximate for Zotero
    tags        TEXT,                      -- JSON list
    extra       TEXT,                      -- JSON (journal, bibcode, ...)
    excluded_at TEXT,                      -- set: this entry is ignored
    PRIMARY KEY (paper_id, import_id)
);

-- The library entries that count: not excluded, from an import that is not excluded.
CREATE VIEW IF NOT EXISTS active_library AS
    SELECT l.* FROM library l JOIN imports i ON i.id = l.import_id
    WHERE l.excluded_at IS NULL AND i.excluded_at IS NULL;

-- Which submission days have been fetched, and when (a day is complete once fetched well after it).
CREATE TABLE IF NOT EXISTS fetched_days (
    day        TEXT PRIMARY KEY,           -- YYYY-MM-DD (UTC submission day)
    fetched_at TEXT NOT NULL,
    n_papers   INTEGER NOT NULL
);

-- A ranked list shown in the UI (one per session / search).
CREATE TABLE IF NOT EXISTS lists (
    id         INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    kind       TEXT NOT NULL,              -- 'daily' | 'search'
    date_from  TEXT,
    date_to    TEXT,
    query      TEXT,
    model      TEXT,                       -- model version that produced the ranking
    excluded_at TEXT                       -- set: the ratings made in this list are not used for training
);
CREATE TABLE IF NOT EXISTS list_items (
    list_id  INTEGER NOT NULL REFERENCES lists(id),
    position INTEGER NOT NULL,
    paper_id TEXT NOT NULL REFERENCES papers(id),
    score    REAL,
    explore  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (list_id, position)
);

-- Per-list extras (JSON): the "why" explanation of each paper at ranking time.
CREATE TABLE IF NOT EXISTS list_meta (
    list_id INTEGER PRIMARY KEY REFERENCES lists(id),
    value   TEXT
);

-- Each time a paper is displayed (dwell time may become an implicit signal later).
CREATE TABLE IF NOT EXISTS views (
    id        INTEGER PRIMARY KEY,
    list_id   INTEGER NOT NULL REFERENCES lists(id),
    paper_id  TEXT NOT NULL REFERENCES papers(id),
    position  INTEGER NOT NULL,
    shown_at  TEXT NOT NULL,
    dwell_ms  INTEGER
);
CREATE INDEX IF NOT EXISTS views_paper ON views(paper_id);

-- Tier votes: 1 = not for me, 2 = neutral, 3 = interesting. The top tier ("to read") is the star (opens).
CREATE TABLE IF NOT EXISTS votes (
    id          INTEGER PRIMARY KEY,
    list_id     INTEGER REFERENCES lists(id),
    paper_id    TEXT NOT NULL REFERENCES papers(id),
    position    INTEGER,
    vote        INTEGER NOT NULL,
    seen_before TEXT,                      -- relative votes only (before schema 1): papers seen earlier
    created_at  TEXT NOT NULL,
    undone_at   TEXT,
    orig_vote   INTEGER,                   -- relative vote 1..5 before schema 1 (kept for reference)
    excluded_at TEXT                       -- set: kept and shown, but not used for training
);

-- Star = "to read": set by key 4, the star button or key s.
CREATE TABLE IF NOT EXISTS opens (
    id         INTEGER PRIMARY KEY,
    paper_id   TEXT NOT NULL REFERENCES papers(id),
    list_id    INTEGER REFERENCES lists(id),
    kind       TEXT NOT NULL,              -- 'pdf' | 'abs' | 'star'
    created_at TEXT NOT NULL,
    undone_at  TEXT,                       -- star removed: no longer a training signal
    archived_at TEXT,                      -- marked as read: hidden from the reading list, signal kept
    excluded_at TEXT                       -- set: kept and shown, but not used for training
);

-- Keywords / key phrases you care about: they shape the ranking before the model has ratings to learn
-- from, and explain why a paper is in a list ("matches: ...").
CREATE TABLE IF NOT EXISTS keywords (
    id     INTEGER PRIMARY KEY,
    phrase TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- Settings the user changed (the defaults are in defaults.toml); value is JSON.
CREATE TABLE IF NOT EXISTS settings (
    section TEXT NOT NULL,
    key     TEXT NOT NULL,
    value   TEXT NOT NULL,
    PRIMARY KEY (section, key)
);

CREATE TABLE IF NOT EXISTS embeddings (
    paper_id TEXT NOT NULL REFERENCES papers(id),
    model    TEXT NOT NULL,
    vec      BLOB NOT NULL,                -- float16 array
    PRIMARY KEY (paper_id, model)
);
"""

PAPER_COLS = ["id", "arxiv_id", "version", "title", "abstract", "authors", "categories",
              "primary_category", "published", "updated", "announced", "comments",
              "journal_ref", "doi", "year", "origin", "fetched_at"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


SCHEMA_VERSION = 5

# Relative votes (1 much lower .. 5 much higher) -> tiers (1 not for me, 2 neutral, 3 interesting).
# In the votes cast before the change, no paper voted 1 or 2 was ever starred; 3 and 4/5 were.
RELATIVE_TO_TIER = {1: 1, 2: 1, 3: 2, 4: 3, 5: 3}


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version == 0 and not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'papers'").fetchone():
        con.executescript(SCHEMA)              # new database: nothing to migrate
        con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        con.commit()
    else:
        _migrate(con, Path(path), version)
    return con


def _columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _migrate(con, path, version):
    """Bring an older database up to SCHEMA_VERSION (PRAGMA user_version). A copy is saved first."""
    if version > SCHEMA_VERSION:
        raise RuntimeError(f"{path} was written by a newer Zenith (schema {version}); please update Zenith")
    if version == SCHEMA_VERSION:
        return
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'votes'").fetchone():
        backup = path.with_name(f"{path.name}.schema{version}.bak")
        if not backup.exists():
            save_copy(con, backup)
    con.execute("PRAGMA foreign_keys = OFF")
    if version < 1:
        # Relative votes become tiers; the original value is kept in orig_vote.
        if "archived_at" not in _columns(con, "opens"):
            con.execute("ALTER TABLE opens ADD COLUMN archived_at TEXT")
        if "orig_vote" not in _columns(con, "votes"):
            con.execute("ALTER TABLE votes ADD COLUMN orig_vote INTEGER")
        case = " ".join(f"WHEN {a} THEN {b}" for a, b in RELATIVE_TO_TIER.items())
        con.execute(f"UPDATE votes SET orig_vote = vote, vote = CASE vote {case} END WHERE orig_vote IS NULL")
        con.execute("DROP TABLE IF EXISTS pinned_searches")
    if version < 2:
        # Imports become batches; lists, ratings and library entries can be excluded from training.
        for table in ("lists", "votes", "opens"):
            if "excluded_at" not in _columns(con, table):
                con.execute(f"ALTER TABLE {table} ADD COLUMN excluded_at TEXT")
        con.execute("ALTER TABLE library RENAME TO library_old")
        con.executescript(SCHEMA)              # creates imports, the new library and the view
        for (source,) in con.execute("SELECT DISTINCT source FROM library_old").fetchall():
            n = con.execute("SELECT COUNT(*) FROM library_old WHERE source = ?", (source,)).fetchone()[0]
            iid = con.execute("INSERT INTO imports (source, name, created_at, n_items) VALUES (?, ?, ?, ?)",
                              (source, f"{source.capitalize()} library", now(), n)).lastrowid
            con.execute("INSERT INTO library (paper_id, import_id, source, date_added, tags, extra) "
                        "SELECT paper_id, ?, source, date_added, tags, extra FROM library_old WHERE source = ?",
                        (iid, source))
        con.execute("DROP TABLE library_old")
    if version < 3:
        # The keywords table (created below) replaces the `preferences` file. The topic matches stored with
        # existing lists referred to that file and used a looser threshold: they are dropped.
        for lid, value in con.execute("SELECT list_id, value FROM list_meta").fetchall():
            whys = json.loads(value or "{}")
            for why in whys.values():
                why.pop("topics", None)
            con.execute("UPDATE list_meta SET value = ? WHERE list_id = ?", (json.dumps(whys, ensure_ascii=False), lid))
    if version < 5:
        # The embeddings were computed with the float models (release models-1); the int8 models (models-2)
        # give slightly different vectors. They are recomputed as needed (new list, retraining).
        con.execute("DELETE FROM embeddings")
    con.executescript(SCHEMA)
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    con.commit()
    con.execute("PRAGMA foreign_keys = ON")


def save_copy(con, path):
    """Copy the open database to `path` as one self-contained file (consistent even while in use)."""
    dst = sqlite3.connect(path)
    con.backup(dst)
    dst.execute("PRAGMA journal_mode = DELETE")
    dst.close()


COPY_DAYS = 30   # copies saved before a format change or a restore are deleted after this many days


def copies(path):
    """The copies saved next to the database `path` (<name>.schemaN.bak, <name>.before-restore-<time>.bak),
    oldest first."""
    path = Path(path)
    return sorted(path.parent.glob(f"{path.name}.*.bak"), key=lambda p: p.stat().st_mtime)


def copies_size(path):
    """Number and total size in bytes of the copies of the database `path`."""
    found = copies(path)
    return len(found), sum(p.stat().st_size for p in found)


def delete_copies(path, older_than_days=None):
    """Delete the copies of the database `path` (with SQLite's side files), or only those older than
    `older_than_days`. Returns how many were deleted."""
    cutoff = None if older_than_days is None else time.time() - older_than_days * 86400
    n = 0
    for p in copies(path):
        if cutoff is not None and p.stat().st_mtime >= cutoff:
            continue
        for f in (p, p.with_name(p.name + "-wal"), p.with_name(p.name + "-shm")):
            f.unlink(missing_ok=True)
        n += 1
    return n


def delete_list(con, list_id):
    """Delete a list and everything done in it: votes, stars (also those marked as read), views."""
    for t in ("votes", "opens", "views", "list_items", "list_meta"):
        con.execute(f"DELETE FROM {t} WHERE list_id = ?", (list_id,))
    con.execute("DELETE FROM lists WHERE id = ?", (list_id,))


def delete_unrated_lists(con):
    """Delete the lists with no rating (no vote or star that is not undone), but the latest list and the
    latest daily list (the one "Resume last list" opens). Returns how many were deleted."""
    keep = {r[0] for r in con.execute("SELECT MAX(id) FROM lists UNION SELECT MAX(id) FROM lists WHERE kind = 'daily'")}
    ids = [r[0] for r in con.execute(
        "SELECT id FROM lists l WHERE "
        "NOT EXISTS (SELECT 1 FROM votes WHERE list_id = l.id AND undone_at IS NULL) AND "
        "NOT EXISTS (SELECT 1 FROM opens WHERE list_id = l.id AND undone_at IS NULL)") if r[0] not in keep]
    for lid in ids:
        delete_list(con, lid)
    con.commit()
    return len(ids)


COMPACT_SHARE = 0.10   # free pages that make compaction worth it, as a share of the file


def compact(con):
    """Give the free pages back to the disk (VACUUM) when they are more than COMPACT_SHARE of the file.
    Returns whether it ran; another connection writing at the time only postpones it."""
    pages = con.execute("PRAGMA page_count").fetchone()[0]
    free = con.execute("PRAGMA freelist_count").fetchone()[0]
    if not pages or free <= COMPACT_SHARE * pages:
        return False
    try:
        con.execute("VACUUM")
    except sqlite3.OperationalError as e:      # e.g. "database is locked"
        log.warning("database not compacted: %s", e)
        return False
    return True


def new_import(con, source, name):
    """Create an import batch; returns its id."""
    return con.execute("INSERT INTO imports (source, name, created_at) VALUES (?, ?, ?)",
                       (source, name, now())).lastrowid


MAX_KEYWORD = 200


def keywords(con):
    """The keywords, in the order they were entered."""
    return [r[0] for r in con.execute("SELECT phrase FROM keywords ORDER BY id")]


def set_keywords(con, phrases):
    """Replace the keywords. Blank lines and repeats (ignoring case) are dropped. Returns the new list."""
    seen, keep = set(), []
    for ph in phrases:
        ph = " ".join(ph.split())[:MAX_KEYWORD]
        if ph and ph.lower() not in seen:
            seen.add(ph.lower())
            keep.append(ph)
    con.execute("DELETE FROM keywords")
    con.executemany("INSERT INTO keywords (phrase) VALUES (?)", [(k,) for k in keep])
    con.commit()
    return keep


def _encode(p):
    row = {k: p.get(k) for k in PAPER_COLS}
    for k in ("authors", "categories"):
        if isinstance(row[k], list):
            row[k] = json.dumps(row[k], ensure_ascii=False)
    row["fetched_at"] = row["fetched_at"] or now()
    return row


def upsert_paper(con, p):
    """Insert or update a paper. Non-empty new values win; existing values are kept otherwise.

    An arXiv record always overwrites library-derived metadata (it is more complete),
    but keeps a previously known `announced` date / DOI if the new record lacks them.
    """
    row = _encode(p)
    cols = ", ".join(PAPER_COLS)
    qs = ", ".join("?" for _ in PAPER_COLS)
    updates = ", ".join(
        # announced: an existing value (possibly the authoritative RSS date) is never overwritten
        f"{c} = COALESCE(papers.{c}, excluded.{c})" if c == "announced" else
        f"{c} = COALESCE(NULLIF(excluded.{c}, ''), papers.{c})"
        for c in PAPER_COLS if c != "id"
    )
    con.execute(
        f"INSERT INTO papers ({cols}) VALUES ({qs}) ON CONFLICT(id) DO UPDATE SET {updates}",
        [row[c] for c in PAPER_COLS],
    )


def merge_doi_duplicates(con):
    """A library item stored as 'doi:<doi>' may later turn out to be an arXiv paper with that DOI.
    Move its library entries to the arXiv record and drop the duplicate. Returns #merged."""
    pairs = con.execute(
        "SELECT d.id AS dup, a.id AS keep FROM papers d JOIN papers a "
        "ON d.id = 'doi:' || lower(a.doi) WHERE a.arxiv_id IS NOT NULL").fetchall()
    for r in pairs:
        con.execute("UPDATE OR IGNORE library SET paper_id = ? WHERE paper_id = ?", (r["keep"], r["dup"]))
        for t in ("votes", "opens"):         # ratings of the duplicate move too
            con.execute(f"UPDATE {t} SET paper_id = ? WHERE paper_id = ?", (r["keep"], r["dup"]))
        for t in ("library", "views", "list_items", "embeddings"):
            con.execute(f"DELETE FROM {t} WHERE paper_id = ?", (r["dup"],))
        con.execute("DELETE FROM papers WHERE id = ?", (r["dup"],))
    con.commit()
    return len(pairs)


def get_paper(con, pid):
    r = con.execute("SELECT * FROM papers WHERE id = ?", (pid,)).fetchone()
    if r is None:
        return None
    d = dict(r)
    d["authors"] = json.loads(d["authors"] or "[]")
    d["categories"] = json.loads(d["categories"] or "[]")
    return d
