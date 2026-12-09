"""Settings (defaults + the user's values in the database), the data folder, the command line's --data-dir."""
import sqlite3

import pytest

from psort import __main__ as cli
from psort import backup, config, db, paths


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
    assert config.load()["data"]["db"] == str((tmp_path / "x" / "psort.sqlite").resolve())
    monkeypatch.delenv(paths.ENV)
    assert paths.data_dir() == paths.default_data_dir().resolve()
    assert paths.default_data_dir().name.lower() == "psort"


def test_cli_data_dir_and_restore_of_a_database_file(world, tmp_path, monkeypatch, capsys):
    world.con.execute("INSERT INTO votes (paper_id, vote, created_at) VALUES (?, 3, '2026-12-01')", (world.arxiv[0],))
    world.con.commit()
    source = tmp_path / "t.sqlite"                               # the `con` fixture's database, still open
    target = tmp_path / "new folder"
    cli.main(["--data-dir", str(target), "stats"])
    assert (target / "psort.sqlite").exists()
    capsys.readouterr()

    cli.main(["--data-dir", str(target), "restore", str(source), "--yes"])
    assert "restored" in capsys.readouterr().out
    c = sqlite3.connect(target / "psort.sqlite")
    assert c.execute("SELECT COUNT(*) FROM votes").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM papers").fetchone()[0] == 150
    assert not list(target.glob("*.bak"))                      # the new folder was empty: nothing to save
    cli.main(["--data-dir", str(target), "restore", str(source), "--yes"])
    assert len(list(target.glob("psort.sqlite.before-restore-*.bak"))) == 1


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
    with pytest.raises(backup.BackupError, match="not a Psort database"):
        backup.read_manifest(empty)


def test_settings_api(client):
    r = client.get("/api/settings").json()
    assert r["values"]["ranking"]["explore_every"] == 10 and r["changed"] == {}
    r = client.put("/api/settings", json={"ranking": {"explore_every": 4}}).json()
    assert r["values"]["ranking"]["explore_every"] == 4 and r["changed"] == {"ranking": {"explore_every": 4}}
    from psort import server
    assert server.CFG["ranking"]["explore_every"] == 4                # in effect without a restart
    bad = client.put("/api/settings", json={"ranking": {"explore_every": "x"}})
    assert bad.status_code == 400 and "number" in bad.json()["detail"]
