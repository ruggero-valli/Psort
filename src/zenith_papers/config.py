"""Settings: the defaults (defaults.toml, shipped with Zenith) overridden by the user's values, which are
stored in the database (table `settings`, so they travel with backups).

load() returns one dict: {section: {key: value}} plus
    cfg["data"] = {"dir": data folder, "db": database file}
    cfg["test_mode"]: True in the sandbox of `app --test`
"""
import json
import os
import re

try:
    import tomllib
except ImportError:  # Python 3.10 (the system Python of Ubuntu 22.04, used by its .deb)
    import tomli as tomllib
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
    cfg["test_mode"] = os.environ.get("ZENITH_TEST") == "1"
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


CATEGORY = re.compile(r"^[a-z][a-z-]*(\.[A-Za-z-]+)?\*?$")      # astro-ph, astro-ph.GA, astro-ph*, gr-qc


def _check_categories(value):
    if not value:
        raise SettingsError("arxiv.categories: choose at least one category")
    bad = [c for c in value if not CATEGORY.match(c)]
    if bad:
        raise SettingsError(f"arxiv.categories: not an arXiv category: {', '.join(bad)} "
                            "(examples: astro-ph, astro-ph.GA, gr-qc, physics.space-ph)")
    return list(dict.fromkeys(value))


def _rule(ok, message):
    """A check: the value if ok(value), else SettingsError(message)."""
    def check(value):
        if not ok(value):
            raise SettingsError(message)
        return value
    return check


# Checks beyond the type of the default.
EXTRA_CHECKS = {
    ("app", "theme"): _rule(lambda v: v in ("system", "light", "dark"), "app.theme: system, light or dark"),
    ("arxiv", "categories"): _check_categories,
    ("embedding", "device"): _rule(lambda v: v in ("auto", "cpu"), "embedding.device: auto or cpu"),
    ("arxiv", "delay_seconds"): _rule(lambda v: v >= 3, "arXiv asks for at least 3 s between requests"),
    ("learning", "half_life_long_days"): _rule(lambda v: v > 0, "a half-life must be positive"),
    ("learning", "half_life_short_days"): _rule(lambda v: v > 0, "a half-life must be positive"),
    ("learning", "short_weight"): _rule(lambda v: v <= 1, "the short-memory share is between 0 and 1"),
    ("learning", "C"): _rule(lambda v: v > 0, "C must be positive"),
}


def save(con, changes):
    """Store {section: {key: value}}. A value equal to the default removes the user's value.
    Unknown keys or wrong types raise SettingsError, and then nothing is stored."""
    base = defaults()
    rows = []
    for section, values in changes.items():
        for key, value in values.items():
            if key not in base.get(section, {}):
                raise SettingsError(f"unknown setting {section}.{key}")
            value = _check(f"{section}.{key}", value, base[section][key])
            if (section, key) in EXTRA_CHECKS:
                value = EXTRA_CHECKS[section, key](value)
            rows.append((section, key, value))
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
