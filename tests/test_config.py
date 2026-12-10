"""Settings (defaults + the user's values in the database), the data folder, the command line's --data-dir."""
import sqlite3
import sys

import pytest

from zenith_papers import __main__ as cli
from zenith_papers import backup, config, db, paths


def test_defaults_are_overridden_by_stored_values(con):
    cfg = config.load(con)
    assert cfg["ranking"]["explore_every"] == 10 and cfg["arxiv"]["categories"] == ["astro-ph*"]
    config.save(con, {"ranking": {"explore_every": 5}, "arxiv": {"categories": ["astro-ph.SR", " gr-qc "]}})
    cfg = config.load(con)
    assert cfg["ranking"]["explore_every"] == 5 and cfg["arxiv"]["categories"] == ["astro-ph.SR", "gr-qc"]
    assert config.user_values(con) == {"arxiv": {"categories": ["astro-ph.SR", "gr-qc"]},
                                       "ranking": {"explore_every": 5}}
    config.save(con, {"ranking": {"explore_every": 10}})       # back to the default: the stored value goes
    assert config.user_values(con) == {"arxiv": {"categories": ["astro-ph.SR", "gr-qc"]}}


@pytest.mark.parametrize("changes", [
    {"ranking": {"nope": 1}},
    {"nope": {"explore_every": 1}},
    {"ranking": {"explore_every": "5"}},
    {"ranking": {"explore_every": 2.5}},
    {"ranking": {"explore_every": -1}},
    {"ranking": {"explore_every": True}},
    {"arxiv": {"categories": "astro-ph*"}},
    {"arxiv": {"categories": ["astro-ph*", ""]}},
    {"arxiv": {"categories": []}},
    {"arxiv": {"categories": ["astro ph"]}},
    {"arxiv": {"categories": ["cat:astro-ph"]}},
    {"arxiv": {"delay_seconds": 1}},
    {"learning": {"C": 0}},
    {"learning": {"half_life_short_days": 0}},
    {"learning": {"short_weight": 1.5}},
])
def test_invalid_settings_store_nothing(con, changes):
    with pytest.raises(config.SettingsError):
        config.save(con, {"learning": {"C": 0.3}, **changes})
    assert config.user_values(con) == {}


def test_float_setting_accepts_integers(con):
    config.save(con, {"learning": {"C": 1}})
    assert config.load(con)["learning"]["C"] == 1.0


def test_unknown_stored_setting_is_ignored(con):
    con.execute("INSERT INTO settings VALUES ('ranking', 'retired', '3')")
    assert "retired" not in config.load(con)["ranking"]


def test_data_folder(tmp_path, monkeypatch):
    monkeypatch.setenv(paths.ENV, str(tmp_path / "x"))
    assert paths.data_dir() == (tmp_path / "x").resolve()
    assert config.load()["data"]["db"] == str((tmp_path / "x" / "zenith.sqlite").resolve())
    monkeypatch.delenv(paths.ENV)
    assert paths.data_dir() == paths.default_data_dir().resolve()
    assert paths.default_data_dir().name == ("zenith-papers" if sys.platform.startswith("linux") else "Zenith")


def test_cli_data_dir_and_restore_of_a_database_file(world, tmp_path, monkeypatch, capsys):
    world.con.execute("INSERT INTO votes (paper_id, vote, created_at) VALUES (?, 3, '2026-12-01')", (world.arxiv[0],))
    world.con.commit()
    source = tmp_path / "t.sqlite"                               # the `con` fixture's database, still open
    target = tmp_path / "new folder"
    cli.main(["--data-dir", str(target), "stats"])
    assert (target / "zenith.sqlite").exists()
    capsys.readouterr()

    cli.main(["--data-dir", str(target), "restore", str(source), "--yes"])
    assert "restored" in capsys.readouterr().out
    c = sqlite3.connect(target / "zenith.sqlite")
    assert c.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 150
    assert not list(target.glob("*.bak"))                      # the new folder was empty: nothing to save
    cli.main(["--data-dir", str(target), "restore", str(source), "--yes"])
    assert len(list(target.glob("zenith.sqlite.before-restore-*.bak"))) == 1


def test_database_file_manifest_and_refusals(con, tmp_path):
    path = tmp_path / "t.sqlite"
    m = backup.read_manifest(path)
    assert m["schema_version"] == db.SCHEMA_VERSION and m["counts"]["papers"] == 0
    newer = tmp_path / "newer.sqlite"
    c = sqlite3.connect(newer)
    c.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION + 1}")
    c.close()
    with pytest.raises(backup.BackupError, match="newer"):
        backup.read_manifest(newer)
    empty = tmp_path / "other.sqlite"
    sqlite3.connect(empty).execute("CREATE TABLE x (y)")
    with pytest.raises(backup.BackupError, match="not a Zenith database"):
        backup.read_manifest(empty)


def test_settings_api(client):
    r = client.get("/api/settings").json()
    assert r["values"]["ranking"]["explore_every"] == 10 and r["changed"] == {}
    r = client.put("/api/settings", json={"ranking": {"explore_every": 4}}).json()
    assert r["values"]["ranking"]["explore_every"] == 4 and r["changed"] == {"ranking": {"explore_every": 4}}
    from zenith_papers import server
    assert server.CFG["ranking"]["explore_every"] == 4                # in effect without a restart
    bad = client.put("/api/settings", json={"ranking": {"explore_every": "x"}})
    assert bad.status_code == 400 and "number" in bad.json()["detail"]


def test_psort_data_becomes_zenith_data(tmp_path, monkeypatch):
    old, new = tmp_path / "psort", tmp_path / "share" / "zenith-papers"
    monkeypatch.setattr(paths, "_psort_data_dir", lambda: old)
    monkeypatch.setattr(paths, "default_data_dir", lambda: new)
    assert paths.adopt_psort_folder() is None                    # no Psort folder: nothing to do
    (old / "test").mkdir(parents=True)
    for f in ("psort.sqlite", "psort.sqlite-wal", "psort_model.npz", "test/psort.sqlite", "zenith.log"):
        (old / f).write_text(f)
    assert paths.adopt_psort_folder() == old
    assert not old.exists() and (new / "zenith.log").exists()
    paths.adopt_psort_files(new)
    assert sorted(p.relative_to(new).as_posix() for p in new.rglob("*") if p.is_file()) == \
        ["test/zenith.sqlite", "zenith.log", "zenith.sqlite", "zenith.sqlite-wal", "zenith_model.npz"]
    assert (new / "zenith.sqlite-wal").read_text() == "psort.sqlite-wal"

    old.mkdir()                                                   # Zenith has its folder already: left alone
    assert paths.adopt_psort_folder() is None and old.exists()
    (new / "psort.sqlite").write_text("other")                     # Zenith has its database already: left alone
    paths.adopt_psort_files(new)
    assert (new / "psort.sqlite").exists() and (new / "zenith.sqlite").read_text() == "psort.sqlite"


def test_psort_folder_is_moved_only_for_the_default_folder(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(paths, "adopt_psort_folder", lambda: calls.append(1))
    monkeypatch.delenv(paths.ENV, raising=False)
    cli.main(["--data-dir", str(tmp_path / "a"), "stats"])
    monkeypatch.setenv(paths.ENV, str(tmp_path / "b"))
    cli.main(["stats"])
    assert calls == []
