"""Backups: export, restore, refusal of foreign or newer files."""
import json
import sqlite3
import zipfile

import pytest

from zenith_papers import backup, db


def rate(con, pid, v):
    con.execute("INSERT INTO votes (paper_id, vote, created_at) VALUES (?, ?, '2026-12-01')", (pid, v))
    con.commit()


def test_export_and_restore(world, tmp_path):
    con = world.con
    rate(con, world.arxiv[0], 3)
    out = tmp_path / "b.zenith"
    m = backup.export(con, out)
    assert m["counts"]["votes"] == 1 and m["counts"]["embeddings"] == 2 * 150 and m["embeddings"]
    assert m["schema_version"] == db.SCHEMA_VERSION
    assert backup.read_manifest(out) == m
    assert not list(tmp_path.glob("*.part"))

    # another computer: an empty database
    other = tmp_path / "other" / "zenith.sqlite"
    db.connect(other).close()
    model = tmp_path / "other" / "model.npz"
    model.write_bytes(b"old model")
    backup.restore(out, other, model)
    c2 = db.connect(other)
    assert c2.execute("SELECT paper_id, vote FROM votes").fetchall()[0][:] == (world.arxiv[0], 3)
    assert c2.execute("SELECT COUNT(*) FROM active_library").fetchone()[0] == len(world.library)
    assert not model.exists()                                 # retrained from the restored ratings
    assert not list((tmp_path / "other").glob("*.bak"))       # it was empty: nothing to save


def test_export_without_embeddings_is_smaller(world, tmp_path):
    full, slim = tmp_path / "full.zenith", tmp_path / "slim.zenith"
    backup.export(world.con, full)
    m = backup.export(world.con, slim, embeddings=False)
    assert m["counts"]["embeddings"] == 0 and not m["embeddings"]
    assert slim.stat().st_size < full.stat().st_size / 2
    assert world.con.execute("SELECT COUNT(*) FROM embeddings").fetchone()[0] == 300   # the original keeps them


def test_restore_overwrites_live_data(world, tmp_path):
    out = tmp_path / "b.zenith"
    backup.export(world.con, out)
    rate(world.con, world.arxiv[1], 1)                         # made after the backup
    path = world.con.execute("PRAGMA database_list").fetchone()[2]
    backup.restore(out, path)
    assert world.con.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 0
    saved = next((tmp_path).glob("t.sqlite.before-restore-*.bak"))
    assert sqlite3.connect(saved).execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 1


def test_bad_backups_are_refused(world, tmp_path):
    junk = tmp_path / "junk.zenith"
    junk.write_bytes(b"not a zip")
    with pytest.raises(backup.BackupError, match="not a zip"):
        backup.read_manifest(junk)
    nodb = tmp_path / "nodb.zenith"
    with zipfile.ZipFile(nodb, "w") as z:
        z.writestr("manifest.json", "{}")
    with pytest.raises(backup.BackupError, match="files missing"):
        backup.read_manifest(nodb)
    out = tmp_path / "b.zenith"
    backup.export(world.con, out)
    newer = tmp_path / "newer.zenith"
    with zipfile.ZipFile(out) as src, zipfile.ZipFile(newer, "w") as dst:
        m = json.loads(src.read("manifest.json")) | {"schema_version": db.SCHEMA_VERSION + 1}
        dst.writestr("manifest.json", json.dumps(m))
        dst.writestr("zenith.sqlite", src.read("zenith.sqlite"))
    with pytest.raises(backup.BackupError, match="newer Zenith"):
        backup.restore(newer, tmp_path / "x.sqlite")
    assert not (tmp_path / "x.sqlite").exists()


def test_a_psort_backup_is_restored(world, tmp_path):
    rate(world.con, world.arxiv[0], 2)
    out, old = tmp_path / "b.zenith", tmp_path / "b.psort"
    backup.export(world.con, out)
    with zipfile.ZipFile(out) as src, zipfile.ZipFile(old, "w") as dst:     # as Psort wrote them
        dst.writestr("manifest.json", src.read("manifest.json"))
        dst.writestr("psort.sqlite", src.read("zenith.sqlite"))
    assert backup.read_manifest(old)["counts"]["votes"] == 1
    target = tmp_path / "other" / "zenith.sqlite"
    backup.restore(old, target)
    assert db.connect(target).execute("SELECT vote FROM votes").fetchone()[0] == 2
