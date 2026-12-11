"""Is there a newer Zenith? Asks GitHub for the repository's releases (tags vX.Y.Z), at most once a day.

Only the version number is sent and received; a failure (offline, rate limit) is silent.
"""
import json
import logging
import re
import threading
import time
import urllib.request

log = logging.getLogger(__name__)
RELEASES = "https://api.github.com/repos/ruggero-valli/Zenith/releases?per_page=30"
PAGE = "https://github.com/ruggero-valli/Zenith/releases/latest"
DAY = 24 * 3600

_lock = threading.Lock()
_cache = {"at": None, "releases": None}


def parse(version):
    """'0.1.0' -> (0, 1, 0, 1); '0.1.0.dev0' -> (0, 1, 0, 0), so a development version sorts before its
    release. None if not a version."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(\.dev\d*|rc\d+|a\d+|b\d+)?", version.strip())
    if not m:
        return None
    return (*map(int, m.groups()[:3]), 0 if m.group(4) else 1)


def latest(releases):
    """The newest published, non-prerelease release among GitHub's list: (version tuple, tag, url)."""
    best = None
    for r in releases:
        v = parse(r.get("tag_name", ""))
        if v is None or r.get("draft") or r.get("prerelease"):
            continue
        if best is None or v > best[0]:
            best = (v, r["tag_name"], r.get("html_url") or PAGE)
    return best


def _releases(timeout=5):
    with _lock:
        if _cache["at"] is None or time.monotonic() - _cache["at"] > DAY:
            try:
                req = urllib.request.Request(RELEASES, headers={"Accept": "application/vnd.github+json",
                                                                "User-Agent": "zenith-update-check"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    _cache["releases"] = json.load(r)
            except Exception as e:
                log.warning("update check failed: %r", e)
                _cache["releases"] = None
            _cache["at"] = time.monotonic()
        return _cache["releases"]


def newer_release(current):
    """{"version", "url"} of a release newer than `current`, else None."""
    rel = _releases()
    best = latest(rel) if rel else None
    mine = parse(current)
    if best is None or mine is None or best[0] <= mine:
        return None
    return {"version": best[1].lstrip("v"), "url": best[2]}
