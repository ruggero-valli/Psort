"""Backups: one .zenith file (a zip) with everything needed to continue on another computer.

    zenith.sqlite    consistent snapshot of the database (SQLite backup API: safe while the app runs)
    manifest.json   app version, schema version, date, counts

Embeddings can be left out (they are ~3 kB per paper and are recomputed from the text); the trained model is
never included (it is retrained in seconds). Restoring replaces the current data, after saving a copy of it.
A plain database file (zenith.sqlite from another data folder) can be restored the same way.
"""
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, db

DB_NAME, MANIFEST = "zenith.sqlite", "manifest.json"
PSORT_DB_NAME = "psort.sqlite"                          # the database's name in a backup made by Psort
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
    return f"zenith-backup-{datetime.now().strftime('%Y-%m-%d')}.zenith"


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


def is_sqlite(path):
    with open(path, "rb") as f:
        return f.read(16) == b"SQLite format 3\x00"


def read_manifest(path):
    """The backup's manifest; for a plain database file, one made from the database itself."""
    if is_sqlite(path):
        con = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
        try:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            if version > db.SCHEMA_VERSION:
                raise BackupError("this database was written by a newer Zenith; please update Zenith")
            return {"format": FORMAT, "app_version": "?", "schema_version": version,
                    "created": datetime.fromtimestamp(Path(path).stat().st_mtime, timezone.utc)
                                       .isoformat(timespec="seconds"),
                    "embeddings": True, "counts": _counts(con)}
        except sqlite3.DatabaseError as e:
            raise BackupError(f"not a Zenith database ({e})")
        finally:
            con.close()
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if MANIFEST not in names or not names & {DB_NAME, PSORT_DB_NAME}:
                raise BackupError("not a Zenith backup (files missing)")
            m = json.loads(z.read(MANIFEST))
    except zipfile.BadZipFile:
        raise BackupError("not a Zenith backup (not a zip file)")
    if m.get("format", 0) > FORMAT or m.get("schema_version", 0) > db.SCHEMA_VERSION:
        raise BackupError(f"this backup was made by a newer Zenith ({m.get('app_version')}); please update Zenith")
    return m


def restore(path, db_path, model_path=None):
    """Replace the database at `db_path` with the backup (or database file) at `path`. The current database,
    unless empty, is copied to `<db>.before-restore-<time>.bak` first. Returns the manifest."""
    manifest = read_manifest(path)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=db_path.parent) as tmp:
        if is_sqlite(path):
            src = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
            dst = sqlite3.connect(Path(tmp) / DB_NAME)
            src.backup(dst)                              # consistent copy, even of a database in use
            dst.close()
            src.close()
        else:
            with zipfile.ZipFile(path) as z:
                name = DB_NAME if DB_NAME in z.namelist() else PSORT_DB_NAME
                (Path(tmp) / DB_NAME).write_bytes(z.read(name))
        incoming = db.connect(Path(tmp) / DB_NAME)       # checks it and migrates an older backup
        try:
            incoming.execute("SELECT COUNT(*) FROM papers").fetchone()
        except sqlite3.DatabaseError as e:
            raise BackupError(f"the backup's database is damaged ({e})")
        live = db.connect(db_path)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        if live.execute("SELECT EXISTS (SELECT 1 FROM papers)").fetchone()[0]:     # nothing to save otherwise
            db.save_copy(live, db_path.with_name(f"{db_path.name}.before-restore-{stamp}.bak"))
        incoming.backup(live)                            # page-by-page copy into the live database
        incoming.close()
        live.close()
    if model_path:
        Path(model_path).unlink(missing_ok=True)         # retrained from the restored ratings
    return manifest
