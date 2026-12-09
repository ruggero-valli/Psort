"""Where Psort keeps its data: one folder per user.

    Linux    ~/.local/share/psort          ($XDG_DATA_HOME/psort)
    macOS    ~/Library/Application Support/Psort
    Windows  %LOCALAPPDATA%\\Psort

`--data-dir` (or the environment variable PSORT_DATA_DIR) chooses another folder.
The folder holds the database (psort.sqlite), the trained model and the copies saved before migrations.
"""
import os
import sys
from pathlib import Path

ENV = "PSORT_DATA_DIR"
DB_NAME = "psort.sqlite"


def default_data_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Psort"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Psort"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "psort"


def data_dir():
    return Path(os.environ.get(ENV) or default_data_dir()).expanduser().resolve()


def db_path(folder=None):
    return Path(folder or data_dir()) / DB_NAME


def test_dir(folder=None):
    """The sandbox of `serve --test`: a copy of the database inside the data folder."""
    return Path(folder or data_dir()) / "test"


MODELS_ENV = "PSORT_MODELS_DIR"


def models_dir():
    """The language models (downloaded once): shared by all data folders, so `--data-dir` and the test
    sandbox do not download them again. PSORT_MODELS_DIR chooses another folder."""
    return Path(os.environ.get(MODELS_ENV) or default_data_dir() / "models").expanduser().resolve()
