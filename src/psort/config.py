"""Settings: the defaults (defaults.toml, shipped with Psort) overridden by the user's values, which are
stored in the database (table `settings`, so they travel with backups).

load() returns one dict: {section: {key: value}} plus
    cfg["data"] = {"dir": data folder, "db": database file}
    cfg["test_mode"]: True in the sandbox of `serve --test`
"""
import json
import os
import tomllib
from pathlib import Path

from . import paths

DEFAULTS_FILE = Path(__file__).with_name("defaults.toml")


class SettingsError(ValueError):
    pass


def defaults():
    with open(DEFAULTS_FILE, "rb") as f:
        return tomllib.load(f)


def load(con=None, folder=None):
    cfg = defaults()
    if con is not None:
        apply(cfg, con)
    folder = Path(folder or paths.data_dir())
    cfg["data"] = {"dir": str(folder), "db": str(paths.db_path(folder))}
    cfg["test_mode"] = os.environ.get("PSORT_TEST") == "1"
    return cfg


def apply(cfg, con):
    """Set the settings in `cfg` (in place) to the defaults overridden by the user's values in `con`."""
    for section, values in defaults().items():
        cfg[section] = dict(values)
    for section, key, value in con.execute("SELECT section, key, value FROM settings"):
        if key in cfg.get(section, {}):                  # settings that no longer exist are ignored
            cfg[section][key] = json.loads(value)
    return cfg


def _check(where, value, default):
    """`value` converted to the type of `default`, or SettingsError."""
    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise SettingsError(f"{where}: expected true or false")
        return value
    if isinstance(default, (int, float)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SettingsError(f"{where}: expected a number")
        if isinstance(default, int) and value != int(value):
            raise SettingsError(f"{where}: expected a whole number")
        if value < 0:
            raise SettingsError(f"{where}: must not be negative")
        return type(default)(value)
    if isinstance(default, list):
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise SettingsError(f"{where}: expected a list of names")
        return [v.strip() for v in value]
    if not isinstance(value, str):
        raise SettingsError(f"{where}: expected text")
    return value


def save(con, changes):
    """Store {section: {key: value}}. A value equal to the default removes the user's value.
    Unknown keys or wrong types raise SettingsError, and then nothing is stored."""
    base = defaults()
    rows = []
    for section, values in changes.items():
        for key, value in values.items():
            if key not in base.get(section, {}):
                raise SettingsError(f"unknown setting {section}.{key}")
            rows.append((section, key, _check(f"{section}.{key}", value, base[section][key])))
    for section, key, value in rows:
        if value == base[section][key]:
            con.execute("DELETE FROM settings WHERE section = ? AND key = ?", (section, key))
        else:
            con.execute("INSERT OR REPLACE INTO settings (section, key, value) VALUES (?, ?, ?)",
                        (section, key, json.dumps(value)))
    con.commit()


def user_values(con):
    """Only the values the user changed: {section: {key: value}}."""
    out = {}
    for section, key, value in con.execute("SELECT section, key, value FROM settings ORDER BY section, key"):
        out.setdefault(section, {})[key] = json.loads(value)
    return out
