"""Where Zenith keeps its data: one folder per user.

    Linux    ~/.local/share/zenith-papers  ($XDG_DATA_HOME/zenith-papers)
    macOS    ~/Library/Application Support/Zenith
    Windows  %LOCALAPPDATA%\\Zenith

`--data-dir` (or the environment variable ZENITH_DATA_DIR) chooses another folder.
The folder holds the database (zenith.sqlite), the trained model and the copies saved before migrations.
"""
import os
import shutil
import sys
from pathlib import Path

ENV = "ZENITH_DATA_DIR"
DB_NAME = "zenith.sqlite"


def default_data_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Zenith"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Zenith"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "zenith-papers"


def data_dir():
    return Path(os.environ.get(ENV) or default_data_dir()).expanduser().resolve()


def db_path(folder=None):
    return Path(folder or data_dir()) / DB_NAME


def test_dir(folder=None):
    """The sandbox of `app --test`: a copy of the database inside the data folder."""
    return Path(folder or data_dir()) / "test"


MODELS_ENV = "ZENITH_MODELS_DIR"


def models_dir():
    """The language models (downloaded once): shared by all data folders, so `--data-dir` and the test
    sandbox do not download them again. ZENITH_MODELS_DIR chooses another folder."""
    return Path(os.environ.get(MODELS_ENV) or default_data_dir() / "models").expanduser().resolve()


# ---------------------------------------------------------------- data of Psort (Zenith's former name)

def _psort_data_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Psort"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Psort"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "psort"


def adopt_psort_folder():
    """Psort's data folder becomes Zenith's, if Zenith has none yet. Returns the folder moved, or None."""
    old, new = _psort_data_dir(), default_data_dir()
    if new.exists() or not old.is_dir():
        return None
    new.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(new))
    return old


def adopt_psort_files(folder):
    """In a data folder (and its test copy): Psort's database and model files get Zenith's names."""
    for d in (Path(folder), test_dir(folder)):
        if not d.is_dir() or (d / DB_NAME).exists():
            continue
        for f in sorted(d.glob("psort.sqlite*")):                 # with -wal, -shm and the migration copies
            f.rename(d / ("zenith.sqlite" + f.name[len("psort.sqlite"):]))
        if (d / "psort_model.npz").exists():
            (d / "psort_model.npz").rename(d / "zenith_model.npz")
