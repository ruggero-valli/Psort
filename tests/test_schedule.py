"""arXiv announcement schedule."""
from datetime import date, datetime, timezone

from zenith_papers import schedule


def test_listing_dates():
    # Tue 1 Dec 2026 20:00 UTC = 15:00 ET, after the cutoff -> Wed window -> Thu 3 Dec listing
    assert schedule.listing_date("2026-12-01T20:00:00Z") == date(2026, 12, 3)
    # Tue 1 Dec 18:00 UTC = 13:00 ET, before the cutoff -> Wed 2 Dec listing
    assert schedule.listing_date("2026-12-01T18:00:00Z") == date(2026, 12, 2)
    # Friday after cutoff and Saturday -> Tuesday listing
    assert schedule.listing_date("2026-12-04T20:00:00Z") == date(2026, 12, 8)
    assert schedule.listing_date("2026-12-05T12:00:00Z") == date(2026, 12, 8)
    # Friday before cutoff -> Monday listing
    assert schedule.listing_date("2026-12-04T12:00:00Z") == date(2026, 12, 7)


def test_announcement_times():
    # Monday's listing is announced Sunday 20:00 ET
    assert schedule.announced_at(date(2026, 12, 7)).isoformat() == "2026-12-07T01:00:00+00:00"
    # a submission day is complete only a few listings later (late announcements)
    assert schedule.day_complete_at(date(2026, 12, 1)) > schedule.announced_at(date(2026, 12, 3))


def test_recent_listings():
    now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    assert schedule.recent_listings(4, now) == [date(2026, 12, d) for d in (3, 2, 1)] + [date(2026, 11, 30)]
    # Thursday 3 Dec 02:00 UTC = Wed 21:00 ET: Thursday's listing is already out
    assert schedule.recent_listings(1, datetime(2026, 12, 3, 2, 0, tzinfo=timezone.utc)) == [date(2026, 12, 3)]
    # Saturday: the latest listing is Friday's
    assert schedule.recent_listings(1, datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)) == [date(2026, 12, 4)]
