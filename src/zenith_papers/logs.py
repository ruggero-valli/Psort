"""The log, zenith.log in the data folder, and the problem reports made from it.

setup() at start: the version and the system, then what goes wrong (job errors with their traceback, failed
requests to arXiv and GitHub, errors in the pages, the server's own) and a few events. The file is kept
under MAX_BYTES: then it becomes zenith.log.1 (the one before is deleted).

report() is the text of a problem report: version, system, the error, the last lines of the log. Nothing
is sent by Zenith: the user opens a GitHub issue with it (and can edit it first), or copies it.
"""
import logging
import logging.handlers
import platform
import sys
import threading
from pathlib import Path

from . import __version__

NAME = "zenith.log"
MAX_BYTES = 1_000_000
ISSUES = "https://github.com/ruggero-valli/Zenith/issues/new"
TAIL_LINES = 40
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

log = logging.getLogger("zenith_papers")
_file = [None]


class _ToLog:
    """In place of sys.stdout and sys.stderr when there is no console (the Windows app): each line goes to
    the log."""

    def __init__(self, level):
        self.level, self.buf = level, ""

    def write(self, text):
        self.buf += text
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            if line.strip():
                logging.getLogger("zenith_papers.console").log(self.level, line)
        return len(text)

    def flush(self):
        pass


def setup(folder, command="", no_console=False):
    """Log to `folder`/zenith.log from now on (Zenith's messages from INFO, other libraries' from WARNING).
    no_console: what is printed goes to the log too."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / NAME
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=1, encoding="utf-8",
                                                   delay=True)
    handler.setFormatter(logging.Formatter(FORMAT, "%Y-%m-%d %H:%M:%S"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.WARNING)
    log.setLevel(logging.INFO)
    _file[0] = path
    if no_console:
        logging.raiseExceptions = False          # a failing log file must not report to itself, endlessly
        sys.stdout, sys.stderr = _ToLog(logging.INFO), _ToLog(logging.WARNING)
    else:                                        # warnings and errors in the terminal too
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(console)
    sys.excepthook = lambda *exc: log.critical("uncaught error", exc_info=exc)
    threading.excepthook = lambda a: log.error("uncaught error in thread %s", a.thread and a.thread.name,
                                               exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    log.info("Zenith %s started (%s) on %s", __version__, command or "app", system())
    return path


def path():
    """The log file, or None if Zenith does not log (tests, selftest)."""
    return _file[0]


def system():
    """The system, in a few words: 'macOS 14.5 arm64, Python 3.12.4'."""
    if sys.platform == "darwin":
        name = f"macOS {platform.mac_ver()[0]}"
    elif sys.platform == "win32":
        name = f"Windows {platform.release()} ({platform.version()})"
    else:
        name = f"Linux {platform.release()}"
        try:
            name += f" ({platform.freedesktop_os_release()['PRETTY_NAME']})"
        except (OSError, AttributeError, KeyError):
            pass
    return f"{name} {platform.machine()}, Python {platform.python_version()}"


def _private(text):
    """The user's home folder (with their name) as ~."""
    home = str(Path.home())
    return text.replace(home, "~") if len(home) > 1 else text


def tail(n=TAIL_LINES):
    """The last `n` lines of the log (from zenith.log.1 too, if zenith.log has fewer), each at most 300
    characters; '' without a log."""
    if not _file[0]:
        return ""
    lines = []
    for p in (_file[0], _file[0].with_name(NAME + ".1")):
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines() + lines
        except OSError:
            continue
        if len(lines) >= n:
            break
    return _private("\n".join(line[:300] for line in lines[-n:]))


def full_text():
    """The whole log (both files), oldest first."""
    if not _file[0]:
        return ""
    parts = []
    for p in (_file[0].with_name(NAME + ".1"), _file[0]):
        try:
            parts.append(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
    return "".join(parts)


def report(error="", page="", extra=None):
    """A problem report: {"title", "text"} (GitHub Markdown); `extra` lines are added under the version."""
    error = _private(str(error or "").strip())
    first = error.splitlines()[0] if error else ""
    title = f"Error: {first[:80]}" if first else "Problem: "
    info = [f"Zenith {__version__} on {system()}", *(extra or [])]
    if page:
        info.append(f"Page: {page}")
    lines = ["**What happened**", "", error or "(describe the problem here)", "",
             "**What I was doing**", "", "(describe here what you did just before)", "",
             "**Zenith**", "", *(f"- {x}" for x in info)]
    log_tail = tail()
    if log_tail:
        lines += ["", f"**The last lines of {NAME}**", "", "```", log_tail, "```"]
    return {"title": title, "text": "\n".join(lines)}
