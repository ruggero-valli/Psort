"""Load bibliographies into the library: .bib / .ris files (any reference manager) and the parsed Zotero
export (data/zotero_library.jsonl).

This module is re-runnable and idempotent.
"""
import hashlib
import json
import re
from pathlib import Path

from . import bibfiles, db, fetch


def _read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def zotero_paper_id(item):
    """Paper id of a library item: its arXiv id, else "doi:<doi>", else a hash of the title ("zot:…")."""
    if item.get("arxiv_id"):
        return item["arxiv_id"]
    if item.get("doi"):
        return "doi:" + item["doi"].lower()
    key = re.sub(r"\W+", "", item["title"].lower())
    return "zot:" + hashlib.sha1(key.encode()).hexdigest()[:12]


def _author_str(a):
    return f"{a['given']} {a['family']}".strip()


def load_zotero(con, path):
    items = _read_jsonl(path)
    arxiv_ids = []
    r = con.execute("SELECT id FROM imports WHERE source = 'zotero' ORDER BY id LIMIT 1").fetchone()
    iid = r[0] if r else db.new_import(con, "zotero", "Zotero library")
    for it in items:
        pid = zotero_paper_id(it)
        if it["doi"] and not it["arxiv_id"]:
            # already known under its arXiv id (merged earlier)?
            r = con.execute("SELECT id FROM papers WHERE doi = ? AND arxiv_id IS NOT NULL",
                            (it["doi"].lower(),)).fetchone()
            if r:
                pid = r["id"]
        if not db.get_paper(con, pid):
            db.upsert_paper(con, {
                "id": pid, "arxiv_id": it["arxiv_id"] or None, "title": it["title"],
                "abstract": it["abstract"], "authors": [_author_str(a) for a in it["authors"]],
                "doi": it["doi"].lower() or None, "year": it["year"],
                "journal_ref": it["journal"], "origin": "zotero",
            })
        con.execute(
            "INSERT OR IGNORE INTO library (paper_id, import_id, source, date_added, tags, extra) "
            "VALUES (?, ?, 'zotero', ?, ?, ?)",
            (pid, iid, it["date_added_approx"] or None, json.dumps(it["tags"], ensure_ascii=False),
             json.dumps({k: it[k] for k in ("journal", "genre", "ads_bibcode", "url")},
                        ensure_ascii=False)))
        if it["arxiv_id"]:
            arxiv_ids.append(it["arxiv_id"])
    con.execute("UPDATE imports SET n_items = (SELECT COUNT(*) FROM library WHERE import_id = ?) WHERE id = ?",
                (iid, iid))
    con.commit()
    return arxiv_ids


def run(con, cfg, data_dir, complete=True, progress=None):
    """Load the Zotero export; then fetch full arXiv metadata for every item with an arXiv id."""
    data_dir = Path(data_dir)
    ids = []
    report = {}
    if (data_dir / "zotero_library.jsonl").exists():
        z = load_zotero(con, data_dir / "zotero_library.jsonl")
        report["zotero"] = len(z)
        ids += z
    if complete and ids:
        report["completed_from_arxiv"], report["not_found_on_arxiv"] = complete_from_arxiv(con, cfg, ids, progress)
    report["merged_doi_duplicates"] = db.merge_doi_duplicates(con)
    return report


def _paper_id(con, item):
    pid = zotero_paper_id({"arxiv_id": item["arxiv_id"] or "", "doi": item["doi"] or "", "title": item["title"]})
    if item["doi"] and not item["arxiv_id"]:
        # already known under its arXiv id?
        r = con.execute("SELECT id FROM papers WHERE doi = ? AND arxiv_id IS NOT NULL", (item["doi"],)).fetchone()
        if r:
            pid = r["id"]
    return pid


def import_items(con, items, source, name):
    """Store parsed bibliography items as one import batch. Returns (import_id, arXiv ids, #skipped)."""
    iid = db.new_import(con, source, name)
    arxiv_ids, skipped = [], 0
    for it in items:
        if not it["title"]:
            skipped += 1
            continue
        pid = _paper_id(con, it)
        if not db.get_paper(con, pid):
            db.upsert_paper(con, {
                "id": pid, "arxiv_id": it["arxiv_id"], "title": it["title"], "abstract": it["abstract"],
                "authors": it["authors"], "doi": it["doi"], "year": it["year"], "journal_ref": it["journal"],
                "origin": source})
        con.execute("INSERT OR IGNORE INTO library (paper_id, import_id, source, date_added, tags, extra) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (pid, iid, source, it["date_added"], json.dumps(it["tags"], ensure_ascii=False),
                     json.dumps(it["extra"], ensure_ascii=False)))
        if it["arxiv_id"]:
            arxiv_ids.append(it["arxiv_id"])
    con.execute("UPDATE imports SET n_items = (SELECT COUNT(*) FROM library WHERE import_id = ?) WHERE id = ?",
                (iid, iid))
    con.commit()
    return iid, arxiv_ids, skipped


def complete_from_arxiv(con, cfg, ids, progress=None):
    """Fetch full arXiv metadata (abstract, all authors, categories) for library items with an arXiv id."""
    todo = [i for i in dict.fromkeys(ids) if not con.execute(
        "SELECT 1 FROM papers WHERE id = ? AND origin = 'arxiv'", (i,)).fetchone()]
    found = fetch.fetch_ids(con, cfg, todo, progress) if todo else set()
    return len(found), sorted(set(todo) - found)


def import_file(con, cfg, path=None, text=None, name=None, complete=True, progress=None):
    """Import a .bib or .ris file (by path, or its `text` with `name` giving the file name) as a new batch."""
    if text is None:
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    name = name or (Path(path).name if path else "bibliography")
    source = bibfiles.format_of(text, Path(name).suffix.lower())
    errors = []                                   # malformed entries: skipped, reported
    items = bibfiles.read_ris(text) if source == "ris" else bibfiles.read_bibtex(text, errors)
    iid, arxiv_ids, skipped = import_items(con, items, source, name)
    report = {"import_id": iid, "name": name, "entries": len(items), "skipped_without_title": skipped,
              "unreadable": [f"{key}: {msg}" for key, msg in errors], "with_arxiv_id": len(set(arxiv_ids))}
    if complete and arxiv_ids:
        report["completed_from_arxiv"], report["not_found_on_arxiv"] = complete_from_arxiv(
            con, cfg, arxiv_ids, progress)
    report["merged_doi_duplicates"] = db.merge_doi_duplicates(con)
    report["in_library"] = con.execute("SELECT COUNT(*) FROM library WHERE import_id = ?", (iid,)).fetchone()[0]
    return report
