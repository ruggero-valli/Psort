"""Backups: one .psort file (a zip) with everything needed to continue on another computer.

    psort.sqlite    consistent snapshot of the database (SQLite backup API: safe while the app runs)
    manifest.json   app version, schema version, date, counts

Embeddings can be left out (they are ~3 kB per paper and are recomputed from the text); the trained model is
never included (it is retrained in seconds). Restoring replaces the current data, after saving a copy of it.
"""
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, db

DB_NAME, MANIFEST = "psort.sqlite", "manifest.json"
FORMAT = 1


class BackupError(ValueError):
    pass


def _counts(con):
    q = lambda sql: con.execute(sql).fetchone()[0]
    return {"papers": q("SELECT COUNT(*) FROM papers"),
            "votes": q("SELECT COUNT(*) FROM votes WHERE undone_at IS NULL"),
            "stars": q("SELECT COUNT(DISTINCT paper_id) FROM opens WHERE undone_at IS NULL"),
            "lists": q("SELECT COUNT(*) FROM lists"),
            "library": q("SELECT COUNT(*) FROM library"),
            "embeddings": q("SELECT COUNT(*) FROM embeddings")}


def default_name():
    return f"psort-backup-{datetime.now().strftime('%Y-%m-%d')}.psort"


def export(con, out_path, embeddings=True):
    """Write a backup of the open database `con` to `out_path`. Returns the manifest."""
    out_path = Path(out_path)
    with tempfile.TemporaryDirectory(dir=out_path.parent) as tmp:
        snap = Path(tmp) / DB_NAME
        dst = sqlite3.connect(snap)
        con.backup(dst)
        if not embeddings:
            dst.execute("DELETE FROM embeddings")
            dst.commit()
            dst.execute("VACUUM")
        dst.execute("PRAGMA journal_mode = DELETE")      # a single self-contained file
        manifest = {"format": FORMAT, "app_version": __version__,
                    "schema_version": dst.execute("PRAGMA user_version").fetchone()[0],
                    "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "embeddings": embeddings, "counts": _counts(dst)}
        dst.close()
        part = out_path.with_name(out_path.name + ".part")
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=2))
            z.write(snap, DB_NAME)
        part.replace(out_path)                           # never leave a half-written backup
    return manifest


def read_manifest(path):
    try:
        with zipfile.ZipFile(path) as z:
            if not {DB_NAME, MANIFEST} <= set(z.namelist()):
                raise BackupError("not a Psort backup (files missing)")
            m = json.loads(z.read(MANIFEST))
    except zipfile.BadZipFile:
        raise BackupError("not a Psort backup (not a zip file)")
    if m.get("format", 0) > FORMAT or m.get("schema_version", 0) > db.SCHEMA_VERSION:
        raise BackupError(f"this backup was made by a newer Psort ({m.get('app_version')}); please update Psort")
    return m


def restore(path, db_path, model_path=None):
    """Replace the database at `db_path` with the backup at `path`. The current database is copied to
    `<db>.before-restore-<time>.bak` first. Returns the manifest."""
    manifest = read_manifest(path)
    db_path = Path(db_path)
    with tempfile.TemporaryDirectory(dir=db_path.parent) as tmp:
        with zipfile.ZipFile(path) as z:
            z.extract(DB_NAME, tmp)
        incoming = db.connect(Path(tmp) / DB_NAME)       # checks it and migrates an older backup
        try:
            incoming.execute("SELECT COUNT(*) FROM papers").fetchone()
        except sqlite3.DatabaseError as e:
            raise BackupError(f"the backup's database is damaged ({e})")
        live = db.connect(db_path)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        db.save_copy(live, db_path.with_name(f"{db_path.name}.before-restore-{stamp}.bak"))
        incoming.backup(live)                            # page-by-page copy into the live database
        incoming.close()
        live.close()
    if model_path:
        Path(model_path).unlink(missing_ok=True)         # retrained from the restored ratings
    return manifest
