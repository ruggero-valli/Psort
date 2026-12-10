"""arXiv announcement schedule.

Submissions close at 14:00 US-Eastern, Monday–Friday. Each window is announced the same evening at
20:00 ET (Sun–Thu evenings), and the listing carries the next weekday's date:

    window closing Mon 14:00 -> listing dated Tue
    ...            Thu 14:00 -> listing dated Fri
    window closing Fri 14:00 -> announced Sun 20:00, listing dated Mon

The "announcement date" used throughout Zenith is that listing date (it matches the RSS pubDate).
arXiv holidays are not modelled; the RSS date overrides the computed one when available.
"""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
CUTOFF = time(14, 0)
ANNOUNCE = time(20, 0)


def _next_weekday(d):
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def cutoff_day(submitted):
    """ET date of the submission deadline that this submission falls under."""
    t = submitted.astimezone(ET)
    d = t.date()
    if d.weekday() < 5 and t.time() < CUTOFF:
        return d
    return _next_weekday(d) if d.weekday() < 5 else _next_weekday(d - timedelta(days=1))


def listing_date(submitted):
    """Listing (announcement) date for a submission time (aware datetime or ISO string)."""
    if isinstance(submitted, str):
        submitted = datetime.fromisoformat(submitted.replace("Z", "+00:00"))
    return _next_weekday(cutoff_day(submitted))


def announced_at(listing):
    """UTC datetime when the listing with this date becomes public."""
    # always the evening before (Monday's listing: Sunday evening)
    return datetime.combine(listing - timedelta(days=1), ANNOUNCE, ET).astimezone(timezone.utc)


# ~4% of papers are announced 1–2 listings late (held for moderation), so a submission day
# is only considered complete this many listings after its scheduled one.
LATE_MARGIN = 2


def day_complete_at(day):
    """UTC time after which (practically) all papers *submitted* on UTC day `day` are announced."""
    listing = listing_date(datetime.combine(day, time(23, 59, 59), timezone.utc))
    for _ in range(LATE_MARGIN):
        listing = _next_weekday(listing)
    return announced_at(listing)


def recent_listings(n, now=None):
    """Dates of the last n listings already announced at `now` (most recent first)."""
    now = now or datetime.now(timezone.utc)
    d = now.astimezone(ET).date() + timedelta(days=1)
    out = []
    while len(out) < n:
        if d.weekday() < 5 and announced_at(d) <= now:
            out.append(d)
        d -= timedelta(days=1)
    return out
