-- Database schema 0 (before 6 Dec 2026): relative votes, no import batches.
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
    origin           TEXT NOT NULL,        -- 'arxiv' | 'zotero' | 'benty'
    fetched_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS papers_published ON papers(published);
CREATE INDEX IF NOT EXISTS papers_doi ON papers(doi);

-- Papers you saved elsewhere: absolute positives (Zotero library).
CREATE TABLE IF NOT EXISTS library (
    paper_id   TEXT NOT NULL REFERENCES papers(id),
    source     TEXT NOT NULL,              -- 'zotero'
    date_added TEXT,                       -- approximate for Zotero
    tags       TEXT,                       -- JSON list
    extra      TEXT,                       -- JSON (journal, bibcode, ...)
    PRIMARY KEY (paper_id, source)
);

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
    model      TEXT                        -- model version that produced the ranking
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

-- Relative votes (1 = much lower ... 5 = much higher) with full context.
CREATE TABLE IF NOT EXISTS votes (
    id          INTEGER PRIMARY KEY,
    list_id     INTEGER REFERENCES lists(id),
    paper_id    TEXT NOT NULL REFERENCES papers(id),
    position    INTEGER,
    vote        INTEGER NOT NULL,
    seen_before TEXT,                      -- JSON list of paper ids seen earlier in this list
    created_at  TEXT NOT NULL,
    undone_at   TEXT
);

-- Opening the PDF / arXiv page = "want to read".
CREATE TABLE IF NOT EXISTS opens (
    id         INTEGER PRIMARY KEY,
    paper_id   TEXT NOT NULL REFERENCES papers(id),
    list_id    INTEGER REFERENCES lists(id),
    kind       TEXT NOT NULL,              -- 'pdf' | 'abs' | 'star'
    created_at TEXT NOT NULL,
    undone_at  TEXT,                       -- star removed: no longer a training signal
    archived_at TEXT                       -- marked as read: hidden from the reading list, signal kept
);

CREATE TABLE IF NOT EXISTS pinned_searches (
    id         INTEGER PRIMARY KEY,
    query      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    weight     REAL NOT NULL DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS embeddings (
    paper_id TEXT NOT NULL REFERENCES papers(id),
    model    TEXT NOT NULL,
    vec      BLOB NOT NULL,                -- float16 array
    PRIMARY KEY (paper_id, model)
);
