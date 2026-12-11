from datetime import UTC, datetime

import pytest

from app.core.clock import FixedClock, SystemClock

pytestmark = pytest.mark.unit


def test_fixed_clock_advances() -> None:
    c = FixedClock(datetime(2026, 1, 1, tzinfo=UTC))
    c.advance(minutes=90)
    assert c.now() == datetime(2026, 1, 1, 1, 30, tzinfo=UTC)


def test_fixed_clock_requires_aware_datetime() -> None:
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 1, 1))


def test_system_clock_is_utc() -> None:
    assert SystemClock().now().tzinfo is UTC
