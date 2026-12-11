"""Storage: upserts, duplicate merging, schema migration, library import."""
import json
import sqlite3
from pathlib import Path

import pytest

from zenith_papers import db, imports


def test_upsert_keeps_existing_values(con):
    db.upsert_paper(con, {"id": "x", "title": "T", "authors": ["A"], "origin": "zotero",
                          "doi": "10.1/a", "announced": "2026-12-03"})
    db.upsert_paper(con, {"id": "x", "title": "T2", "authors": ["A", "B"], "origin": "arxiv",
                          "doi": "", "announced": "2026-12-04"})
    p = db.get_paper(con, "x")
    assert p["title"] == "T2" and p["authors"] == ["A", "B"] and p["origin"] == "arxiv"
    assert p["doi"] == "10.1/a"                    # empty new value: old one kept
    assert p["announced"] == "2026-12-03"          # an announcement date is never overwritten


def test_get_missing_paper(con):
    assert db.get_paper(con, "nope") is None


def test_merge_doi_duplicates(con):
    db.upsert_paper(con, {"id": "doi:10.1/a", "title": "T", "authors": [], "origin": "zotero"})
    iid = db.new_import(con, "zotero", "Zotero")
    con.execute("INSERT INTO library (paper_id, import_id, source) VALUES ('doi:10.1/a', ?, 'zotero')", (iid,))
    db.upsert_paper(con, {"id": "2612.00001", "arxiv_id": "2612.00001", "title": "T", "authors": [],
                          "doi": "10.1/A".lower(), "origin": "arxiv"})
    assert db.merge_doi_duplicates(con) == 1
    assert db.get_paper(con, "doi:10.1/a") is None
    assert con.execute("SELECT paper_id FROM library").fetchone()[0] == "2612.00001"
    assert db.merge_doi_duplicates(con) == 0


SCHEMA0 = (Path(__file__).parent / "data" / "schema0.sql").read_text()


def _old_database(path):
    """A database as written before schema 1: relative votes 1..5, a library without import batches."""
    con = sqlite3.connect(path)
    con.executescript(SCHEMA0)
    con.execute("INSERT INTO papers (id, title, authors, origin, fetched_at) VALUES ('p', 'T', '[]', 'arxiv', 'x')")
    con.execute("INSERT INTO papers (id, title, authors, origin, fetched_at) VALUES ('z', 'Z', '[]', 'zotero', 'x')")
    con.execute("INSERT INTO library (paper_id, source, date_added, tags) VALUES ('z', 'zotero', '2024-01-02', '[]')")
    con.execute("INSERT INTO lists (id, created_at, kind) VALUES (1, 'x', 'daily')")
    for v in (1, 2, 3, 4, 5):
        con.execute("INSERT INTO votes (list_id, paper_id, vote, created_at) VALUES (1, 'p', ?, '2026-12-01')", (v,))
    con.execute("INSERT INTO opens (paper_id, kind, created_at) VALUES ('p', 'pdf', '2026-12-01')")
    con.commit()
    con.close()


def test_migration_from_schema0(tmp_path):
    path = tmp_path / "old.sqlite"
    _old_database(path)
    con = db.connect(path)
    rows = [tuple(r) for r in con.execute("SELECT orig_vote, vote FROM votes ORDER BY id")]
    assert rows == [(1, 1), (2, 1), (3, 2), (4, 3), (5, 3)]
    assert con.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'pinned_searches'").fetchone()
    # the library became one import batch, entries kept
    imp = con.execute("SELECT * FROM imports").fetchall()
    assert [(r["source"], r["name"], r["n_items"]) for r in imp] == [("zotero", "Zotero library", 1)]
    lib = con.execute("SELECT * FROM active_library").fetchone()
    assert (lib["paper_id"], lib["import_id"], lib["date_added"]) == ("z", imp[0]["id"], "2024-01-02")
    for table in ("lists", "votes", "opens"):
        assert "excluded_at" in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
    # a copy of the old database was kept, unchanged
    backup = sqlite3.connect(tmp_path / "old.sqlite.schema0.bak")
    assert [r[0] for r in backup.execute("SELECT vote FROM votes ORDER BY id")] == [1, 2, 3, 4, 5]
    con.close()
    # connecting again changes nothing
    con = db.connect(path)
    assert [tuple(r) for r in con.execute("SELECT orig_vote, vote FROM votes ORDER BY id")] == rows
    assert con.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 1


def test_migration_from_schema1(tmp_path):
    """Schema 1 (tiers) -> 2: only the import batches and exclusion columns are new."""
    path = tmp_path / "v1.sqlite"
    _old_database(path)
    db.connect(path).close()                               # -> current
    con = sqlite3.connect(path)                            # make it look like schema 1 again
    con.executescript("""
        DROP VIEW active_library; ALTER TABLE library RENAME TO l2;
        CREATE TABLE library (paper_id TEXT, source TEXT, date_added TEXT, tags TEXT, extra TEXT,
                              PRIMARY KEY (paper_id, source));
        INSERT INTO library SELECT paper_id, source, date_added, tags, extra FROM l2; DROP TABLE l2;
        DROP TABLE imports;
        ALTER TABLE lists DROP COLUMN excluded_at; ALTER TABLE votes DROP COLUMN excluded_at;
        ALTER TABLE opens DROP COLUMN excluded_at; PRAGMA user_version = 1;""")
    con.close()
    con = db.connect(path)
    assert con.execute("SELECT COUNT(*) FROM active_library").fetchone()[0] == 1
    assert [tuple(r) for r in con.execute("SELECT vote FROM votes ORDER BY id")] == [(1,), (1,), (2,), (3,), (3,)]
    assert (tmp_path / "v1.sqlite.schema1.bak").exists()


def test_migration_from_schema2(tmp_path):
    """Schema 2 -> 3: the keywords table; topic matches stored with lists are dropped, the rest kept."""
    path = tmp_path / "v2.sqlite"
    con = db.connect(path)
    con.execute("INSERT INTO lists (id, created_at, kind) VALUES (1, '2026-12-01', 'daily')")
    con.execute("""INSERT INTO list_meta VALUES (1, '{"a": {"topics": [{"topic": "Be stars", "level": 3}], "author": {"name": "X", "n": 9}}, "b": {}}')""")
    con.executescript("DROP TABLE keywords; PRAGMA user_version = 2;")
    con.close()
    con = db.connect(path)
    assert json.loads(con.execute("SELECT value FROM list_meta").fetchone()[0]) == {"a": {"author": {"name": "X", "n": 9}}, "b": {}}
    assert db.keywords(con) == []


def test_migration_from_schema4_drops_the_float_embeddings(tmp_path):
    path = tmp_path / "old.sqlite"
    con = db.connect(path)
    db.upsert_paper(con, {"id": "2401.00001", "title": "T", "authors": ["A"], "origin": "arxiv"})
    con.execute("INSERT INTO embeddings VALUES ('2401.00001', 'bge', x'00')")
    con.executescript("PRAGMA user_version = 4;")
    con.close()
    con = db.connect(path)
    assert con.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0] == 0      # recomputed with the int8 models
    assert con.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 1
    assert (tmp_path / "old.sqlite.schema4.bak").exists()


def test_keywords_are_cleaned(con):
    assert db.set_keywords(con, [" Be  stars ", "", "be stars", "common envelope", "\t"]) == ["Be stars", "common envelope"]
    assert db.keywords(con) == ["Be stars", "common envelope"]
    assert db.set_keywords(con, []) == [] and db.keywords(con) == []


def test_newer_database_is_refused(tmp_path):
    path = tmp_path / "future.sqlite"
    db.connect(path).close()
    con = sqlite3.connect(path)
    con.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION + 1}")
    con.close()
    with pytest.raises(RuntimeError, match="newer Zenith"):
        db.connect(path)


def test_new_database_is_current(tmp_path):
    con = db.connect(tmp_path / "new.sqlite")
    assert con.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert not list(tmp_path.glob("*.bak"))          # nothing to back up


def test_zotero_ids():
    assert imports.zotero_paper_id({"arxiv_id": "1234.5678", "doi": "x", "title": "t"}) == "1234.5678"
    assert imports.zotero_paper_id({"arxiv_id": "", "doi": "10.1/AB", "title": "t"}) == "doi:10.1/ab"
    a = imports.zotero_paper_id({"arxiv_id": "", "doi": "", "title": "Some Title!"})
    b = imports.zotero_paper_id({"arxiv_id": "", "doi": "", "title": "some  title"})
    assert a == b and a.startswith("zot:")


ITEM = {"title": "Paper", "authors": [{"family": "Langer", "given": "N."}], "abstract": "abs",
        "year": 2020, "date_added_approx": "2024-01-02", "journal": "A&A", "genre": "journalArticle",
        "doi": "10.1/X", "arxiv_id": "", "ads_bibcode": "", "tags": ["tides"], "url": ""}


def test_load_zotero_idempotent(con, tmp_path):
    f = tmp_path / "z.jsonl"
    f.write_text(json.dumps(ITEM) + "\n")
    imports.load_zotero(con, f)
    imports.load_zotero(con, f)
    assert con.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 1
    assert db.get_paper(con, "doi:10.1/x")["authors"] == ["N. Langer"]
    lib = con.execute("SELECT * FROM library").fetchone()
    assert lib["date_added"] == "2024-01-02" and json.loads(lib["tags"]) == ["tides"]


def test_import_run_completes_from_arxiv(con, tmp_path, monkeypatch):
    from zenith_papers import fetch
    items = [ITEM | {"arxiv_id": "2001.00001", "doi": ""}, ITEM | {"arxiv_id": "2001.00002", "doi": "",
                                                                  "title": "Other"}]
    (tmp_path / "zotero_library.jsonl").write_text("\n".join(json.dumps(i) for i in items) + "\n")
    asked = []
    monkeypatch.setattr(fetch, "fetch_ids", lambda con, cfg, ids, progress=None: asked.extend(ids) or {"2001.00001"})
    rep = imports.run(con, {}, tmp_path)
    assert rep["zotero"] == 2 and asked == ["2001.00001", "2001.00002"]
    assert rep["not_found_on_arxiv"] == ["2001.00002"]


def test_backup_copies_are_single_files(tmp_path):
    path = tmp_path / "old.sqlite"
    _old_database(path)
    db.connect(path).close()
    bak = tmp_path / "old.sqlite.schema0.bak"
    assert sqlite3.connect(bak).execute("PRAGMA journal_mode").fetchone()[0] == "delete"


def test_copies_are_listed_and_old_ones_deleted(tmp_path):
    import os
    import time
    path = tmp_path / "zenith.sqlite"
    db.connect(path).close()
    old = tmp_path / "zenith.sqlite.schema3.bak"
    new = tmp_path / "zenith.sqlite.before-restore-20261211-120000.bak"
    for f in (old, new, tmp_path / "zenith.sqlite.schema3.bak-wal", tmp_path / "other.sqlite.schema3.bak"):
        f.write_bytes(b"x" * 10)
    month_ago = time.time() - (db.COPY_DAYS + 1) * 86400
    os.utime(old, (month_ago, month_ago))
    assert db.copies(path) == [old, new]
    assert db.copies_size(path) == (2, 20)
    assert db.delete_copies(path, older_than_days=db.COPY_DAYS) == 1
    assert db.copies(path) == [new]
    assert not (tmp_path / "zenith.sqlite.schema3.bak-wal").exists()
    assert path.exists() and (tmp_path / "other.sqlite.schema3.bak").exists()   # only this database's copies
    assert db.delete_copies(path) == 1 and db.copies(path) == []


def test_delete_unrated_lists(con):
    db.upsert_paper(con, {"id": "p", "title": "T", "authors": [], "origin": "arxiv"})
    t = "2026-12-01T10:00:00+00:00"

    def new_list(kind="daily"):
        lid = con.execute("INSERT INTO lists (created_at, kind) VALUES (?, ?)", (t, kind)).lastrowid
        con.execute("INSERT INTO list_items (list_id, position, paper_id) VALUES (?, 0, 'p')", (lid,))
        con.execute("INSERT INTO list_meta (list_id, value) VALUES (?, '{}')", (lid,))
        con.execute("INSERT INTO views (list_id, paper_id, position, shown_at) VALUES (?, 'p', 0, ?)", (lid, t))
        return lid

    voted, starred, undone, empty, daily, search = [new_list() for _ in range(5)] + [new_list("search")]
    con.execute("INSERT INTO votes (list_id, paper_id, vote, created_at) VALUES (?, 'p', 1, ?)", (voted, t))
    con.execute("INSERT INTO opens (list_id, paper_id, kind, created_at) VALUES (?, 'p', 'star', ?)", (starred, t))
    con.execute("INSERT INTO votes (list_id, paper_id, vote, created_at, undone_at) VALUES (?, 'p', 1, ?, ?)",
                (undone, t, t))
    assert db.delete_unrated_lists(con) == 2                    # the latest (search) and latest daily list stay
    assert [r[0] for r in con.execute("SELECT id FROM lists ORDER BY id")] == [voted, starred, daily, search]
    for table in ("list_items", "list_meta", "views"):
        assert {r[0] for r in con.execute(f"SELECT list_id FROM {table}")} == {voted, starred, daily, search}
    assert con.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 1   # the undone vote went with its list
    assert db.delete_unrated_lists(con) == 0


def test_compact(con):
    db.upsert_paper(con, {"id": "p", "title": "T", "authors": [], "origin": "arxiv"})
    assert not db.compact(con)                                  # nothing to give back
    lid = con.execute("INSERT INTO lists (created_at, kind) VALUES ('t', 'daily')").lastrowid
    con.executemany("INSERT INTO list_meta (list_id, value) VALUES (?, ?)", [(lid, "x" * 400_000)])
    con.commit()
    con.execute("DELETE FROM list_meta")
    con.commit()
    assert con.execute("PRAGMA freelist_count").fetchone()[0] > 0
    assert db.compact(con)
    assert con.execute("PRAGMA freelist_count").fetchone()[0] == 0
