"""Fetch papers from arXiv.

- fetch_range(): all papers in the configured categories submitted in a date range (arXiv API).
  A category match on ANY category is enough, so cross-listings are included.
- fetch_latest(): the latest announcement (new + cross-listed, no replacements), via RSS,
  then full metadata via the API.
- fetch_ids(): metadata for specific arXiv ids (used by the importers).
"""
import fnmatch
import re
from contextlib import contextmanager
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from . import db, schedule

API = "https://export.arxiv.org/api/query"
RSS = "https://rss.arxiv.org/rss/{feed}"
NS = {"a": "http://www.w3.org/2005/Atom",
      "arxiv": "http://arxiv.org/schemas/atom",
      "os": "http://a9.com/-/spec/opensearch/1.1/"}

_last_request = [0.0]
_request_lock = threading.Lock()        # one request at a time, also across threads (imports, lists)
_waits = threading.local()              # report_waits(): this thread's callback for waits after refusals

# When arXiv refuses a request for a while (429 Too Many Requests, 503 Service Unavailable), wait this long
# before each further attempt, unless it says how long (Retry-After, at most MAX_RETRY_AFTER s).
BUSY_WAITS = (15, 30, 60, 120, 120)
MAX_RETRY_AFTER = 300
BUSY = (429, 503)
TRANSIENT = (500, 502, 504)


@contextmanager
def report_waits(callback):
    """While in this block, waits for arXiv in this thread are announced as callback(message)."""
    _waits.callback = callback
    try:
        yield
    finally:
        _waits.callback = None


def _announce_wait(message):
    callback = getattr(_waits, "callback", None)
    if callback:
        callback(message)
    else:
        print(message, flush=True)


def _retry_after(err):
    """Seconds arXiv asks to wait (Retry-After in seconds), or None."""
    try:
        return min(MAX_RETRY_AFTER, max(1, int(err.headers.get("Retry-After"))))
    except (TypeError, ValueError, AttributeError):
        return None


def use_system_certificates():
    """Check HTTPS certificates against the operating system's store (macOS Keychain, Windows certificate
    store, Linux CA files), for every HTTPS request of the process: the Python inside the installers has
    no certificate file of its own, and Windows downloads root certificates only when first needed."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception as e:                       # Python's default (works where OpenSSL finds a CA file)
        print(f"truststore unavailable ({e}); using Python's default certificates", flush=True)


def _get(url, cfg, retries=4):
    """HTTP GET respecting arXiv's rate limit (delay_seconds between the end of one request and the start
    of the next), with retries on transient errors; when arXiv refuses requests for a while (429, 503),
    up to len(BUSY_WAITS) more attempts, further and further apart."""
    delay = cfg["arxiv"]["delay_seconds"]
    attempt = busy = 0
    while True:
        with _request_lock:
            wait = _last_request[0] + delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            req = urllib.request.Request(url, headers={"User-Agent": cfg["arxiv"]["user_agent"]})
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code not in BUSY + TRANSIENT:
                    print(f"arXiv request failed: {e!r} ({url[:200]})", flush=True)
                    raise
                error = e
            except (urllib.error.URLError, TimeoutError) as e:
                error = e
            finally:
                _last_request[0] = time.monotonic()
        # in the log (zenith.log in the data folder of the Windows app), to find out why arXiv failed
        print(f"arXiv request failed after {_last_request[0] - t0:.1f} s: {error!r} ({url[:200]})", flush=True)
        if getattr(error, "code", None) in BUSY:
            if busy == len(BUSY_WAITS):
                raise error
            wait = _retry_after(error) or BUSY_WAITS[busy]
            busy += 1
            _announce_wait(f"arXiv is busy; trying again in {wait} s")
            time.sleep(wait)
            _announce_wait(f"arXiv is busy; trying again (attempt {busy + 1} of {len(BUSY_WAITS) + 1})")
        else:
            attempt += 1
            if attempt == retries:
                raise error
            time.sleep(delay * (attempt + 1))


def split_id(raw):
    """'http://arxiv.org/abs/2612.02902v1' -> ('2612.02902', 'v1')"""
    m = re.search(r"abs/(.+?)(v\d+)?$", raw)
    return m.group(1), (m.group(2) or "")


def _clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def parse_entry(e):
    aid, ver = split_id(e.findtext("a:id", namespaces=NS))
    published = e.findtext("a:published", namespaces=NS) or ""
    prim = e.find("arxiv:primary_category", NS)
    return {
        "id": aid,
        "arxiv_id": aid,
        "version": ver,
        "title": _clean(e.findtext("a:title", namespaces=NS)),
        "abstract": _clean(e.findtext("a:summary", namespaces=NS)),
        "authors": [_clean(a.findtext("a:name", namespaces=NS)) for a in e.findall("a:author", NS)],
        "categories": [c.get("term") for c in e.findall("a:category", NS)],
        "primary_category": prim.get("term") if prim is not None else None,
        "published": published,
        "updated": e.findtext("a:updated", namespaces=NS),
        "comments": _clean(e.findtext("arxiv:comment", namespaces=NS)),
        "journal_ref": _clean(e.findtext("arxiv:journal_ref", namespaces=NS)),
        "doi": _clean(e.findtext("arxiv:doi", namespaces=NS)),
        "year": int(published[:4]) if published[:4].isdigit() else None,
        "announced": schedule.listing_date(published).isoformat() if published else None,
        "origin": "arxiv",
    }


def _api_pages(params, cfg, progress=None):
    """Yield parsed entries for an API query, page by page."""
    size = cfg["arxiv"]["page_size"]
    start, total = 0, None
    while total is None or start < total:
        q = dict(params, start=start, max_results=size)
        root = ET.fromstring(_get(API + "?" + urllib.parse.urlencode(q), cfg))
        total = int(root.findtext("os:totalResults", namespaces=NS) or 0)
        entries = root.findall("a:entry", NS)
        if not entries and start < total:
            # arXiv occasionally returns an empty page; retry once, then give up on the rest
            root = ET.fromstring(_get(API + "?" + urllib.parse.urlencode(q), cfg))
            entries = root.findall("a:entry", NS)
            if not entries:
                raise RuntimeError(f"arXiv returned an empty page at {start}/{total}")
        for e in entries:
            if e.find("a:title", NS) is not None and e.findtext("a:title", namespaces=NS) != "Error":
                yield parse_entry(e)
        start += len(entries)
        if progress:
            progress(min(start, total), total)


def rss_feeds(categories):
    """The RSS feeds of the latest announcement for these categories: an archive's feed covers its
    subcategories ("astro-ph*" -> astro-ph), a subcategory has its own (astro-ph.GA)."""
    feeds = [c.rstrip("*").rstrip(".") for c in categories]
    return list(dict.fromkeys(f for f in feeds if not any(f.startswith(g + ".") for g in feeds)))


def in_categories(paper_categories, patterns):
    """True if ANY of the paper's categories matches one of the patterns (wildcards allowed)."""
    return any(fnmatch.fnmatchcase(c, p) for c in paper_categories for p in patterns)


def _cat_query(cfg):
    cats = cfg["arxiv"]["categories"]
    return "(" + " OR ".join(f"cat:{c}" for c in cats) + ")"


def fetch_range(con, cfg, d_from, d_to, progress=None):
    """Fetch all papers submitted on days d_from..d_to (inclusive, UTC). Returns #papers stored.

    A submission day is complete once it was fetched after the announcement covering its last
    submissions (see schedule.py); complete days are skipped.
    """
    d_from, d_to = _as_date(d_from), _as_date(d_to)
    days = [d_from + timedelta(n) for n in range((d_to - d_from).days + 1)]
    done = {r["day"]: r["fetched_at"] for r in con.execute("SELECT * FROM fetched_days")}
    last_announcement = schedule.announced_at(schedule.recent_listings(1)[0])

    def needed(d):
        t = done.get(d.isoformat())
        if t is None:
            return True
        t = datetime.fromisoformat(t)
        # complete, or nothing has been announced since the last fetch
        return t < schedule.day_complete_at(d) and t < last_announcement

    days = [d for d in days if needed(d)]
    if not days:
        return 0
    # one query over the remaining span (cheaper than one per day)
    lo, hi = days[0], days[-1]
    q = {"search_query": f"{_cat_query(cfg)} AND submittedDate:[{lo:%Y%m%d}0000 TO {hi:%Y%m%d}2359]",
         "sortBy": "submittedDate", "sortOrder": "ascending"}
    per_day, n = {}, 0
    for p in _api_pages(q, cfg, progress):
        db.upsert_paper(con, p)
        per_day[p["published"][:10]] = per_day.get(p["published"][:10], 0) + 1
        n += 1
    stamp = db.now()
    for d in days:
        con.execute("INSERT OR REPLACE INTO fetched_days VALUES (?, ?, ?)",
                    (d.isoformat(), stamp, per_day.get(d.isoformat(), 0)))
    con.commit()
    return n


def fetch_ids(con, cfg, ids, progress=None):
    """Fetch metadata for a list of arXiv ids. Returns the set of ids found."""
    found = set()
    ids = list(dict.fromkeys(ids))
    chunk = 100
    if progress:
        progress(0, len(ids))
    for i in range(0, len(ids), chunk):
        part = ids[i:i + chunk]
        for p in _api_pages({"id_list": ",".join(part)}, cfg):
            db.upsert_paper(con, p)
            found.add(p["id"])
        con.commit()
        if progress:
            progress(min(i + chunk, len(ids)), len(ids))
    return found


def latest_announcement_ids(cfg):
    """Return (announcement_date, [arXiv ids]) of new + cross-listed papers in the RSS feeds."""
    ids, ann = [], None
    for feed in rss_feeds(cfg["arxiv"]["categories"]):
        root = ET.fromstring(_get(RSS.format(feed=feed), cfg))
        ch = root.find("channel")
        pub = ch.findtext("pubDate")
        if pub:
            ann = parsedate_to_datetime(pub).date()
        for item in ch.findall("item"):
            typ = item.findtext("{http://arxiv.org/schemas/atom}announce_type") or ""
            if typ not in ("new", "cross"):
                continue
            m = re.search(r"abs/(.+)$", item.findtext("link") or "")
            if m:
                ids.append(m.group(1))
    return ann, list(dict.fromkeys(ids))


def fetch_latest(con, cfg, progress=None):
    """Fetch the latest announcement. Returns (announcement_date, [ids])."""
    ann, ids = latest_announcement_ids(cfg)
    missing = [i for i in ids if not con.execute(
        "SELECT 1 FROM papers WHERE id = ? AND origin = 'arxiv'", (i,)).fetchone()]
    if missing:
        fetch_ids(con, cfg, missing, progress)
    if ann:
        con.executemany("UPDATE papers SET announced = ? WHERE id = ?",
                        [(ann.isoformat(), i) for i in ids])
    con.commit()
    return ann, ids


def _as_date(d):
    return d if isinstance(d, date) else date.fromisoformat(d)


def today_utc():
    return datetime.now(timezone.utc).date()
