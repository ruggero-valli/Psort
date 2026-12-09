"""Load config.toml (project root)."""
import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(path=None):
    path = Path(path or ROOT / "config.toml")
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["data"]["db"] = str(ROOT / cfg["data"]["db"])  # absolute paths are kept as they are
    # Test mode: everything goes to a separate copy of the database; the real one is never touched.
    cfg["test_mode"] = os.environ.get("PSORT_TEST") == "1"
    if cfg["test_mode"]:
        cfg["data"]["real_db"] = cfg["data"]["db"]
        cfg["data"]["db"] = str(test_db_path(cfg["data"]["db"]))
    return cfg


def test_db_path(real_db):
    real_db = Path(real_db)
    return real_db.with_name(real_db.stem + "_test" + real_db.suffix)
