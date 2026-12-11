from datetime import UTC, date, datetime

import pytest

from app.services.digest_schedule import next_digest

pytestmark = pytest.mark.unit


def utc(*a: int) -> datetime:
    return datetime(*a, tzinfo=UTC)


def test_ist_daily_runs_45_minutes_before_delivery() -> None:
    # 08:00 IST = 02:30 UTC; run at 01:45 UTC.
    nxt = next_digest(utc(2026, 12, 11, 0, 0), "08:00", "Asia/Kolkata", "daily")
    assert nxt.run_at == utc(2026, 12, 11, 1, 45)
    assert nxt.deliver_at == utc(2026, 12, 11, 2, 30)
    assert nxt.digest_date == date(2026, 12, 11)


def test_after_todays_run_moves_to_tomorrow() -> None:
    nxt = next_digest(utc(2026, 12, 11, 1, 45), "08:00", "Asia/Kolkata", "daily")
    assert nxt.run_at == utc(2026, 12, 12, 1, 45) and nxt.digest_date == date(2026, 12, 12)


def test_us_eastern_across_spring_forward() -> None:
    # 2027-03-14 is the US DST switch: 08:00 EST = 13:00 UTC, 08:00 EDT = 12:00 UTC.
    before = next_digest(utc(2027, 3, 13, 14, 0), "08:00", "America/New_York", "daily", 0)
    assert before.deliver_at == utc(2027, 3, 14, 12, 0)
    earlier = next_digest(utc(2027, 3, 12, 14, 0), "08:00", "America/New_York", "daily", 0)
    assert earlier.deliver_at == utc(2027, 3, 13, 13, 0)


def test_us_eastern_across_fall_back() -> None:
    # 2026-11-01 ends DST: 08:00 EDT = 12:00 UTC on Oct 31, 08:00 EST = 13:00 UTC on Nov 1.
    nxt = next_digest(utc(2026, 10, 31, 13, 0), "08:00", "America/New_York", "daily", 0)
    assert nxt.deliver_at == utc(2026, 11, 1, 13, 0)


def test_weekdays_skip_the_weekend() -> None:
    # Fri 2026-12-11 after the run -> Mon 2026-12-14.
    nxt = next_digest(utc(2026, 12, 11, 3, 0), "08:00", "Asia/Kolkata", "weekdays")
    assert nxt.digest_date == date(2026, 12, 14)
    sat = next_digest(utc(2026, 12, 12, 0, 0), "08:00", "Asia/Kolkata", "weekdays")
    assert sat.digest_date == date(2026, 12, 14)


def test_weekly_is_monday() -> None:
    nxt = next_digest(utc(2026, 12, 8, 0, 0), "07:30", "Europe/Berlin", "weekly")
    assert nxt.digest_date == date(2026, 12, 14) and nxt.digest_date.weekday() == 0
    assert nxt.deliver_at == utc(2026, 12, 14, 6, 30)


def test_local_date_differs_from_utc_date() -> None:
    # 20:00 UTC on Dec 11 is already Dec 12 in IST; a 07:00 delivery is that morning.
    nxt = next_digest(utc(2026, 12, 11, 20, 0), "07:00", "Asia/Kolkata", "daily", 0)
    assert nxt.digest_date == date(2026, 12, 12) and nxt.deliver_at == utc(2026, 12, 12, 1, 30)
