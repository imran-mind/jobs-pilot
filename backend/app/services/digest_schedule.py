"""When does a user's next digest run? Pure and DST-safe (zoneinfo).

The digest is *delivered* at `delivery_time` local time on allowed days (daily: every day,
weekdays: Mon-Fri, weekly: Monday). The run starts `lead_minutes` earlier so matching and
tailoring finish in time. `digest_date` is the local delivery date (the idempotency key).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models.preferences import Frequency


@dataclass(frozen=True)
class NextDigest:
    run_at: datetime  # UTC
    deliver_at: datetime  # UTC
    digest_date: date  # local delivery date


def allowed(day: date, frequency: Frequency) -> bool:
    if frequency == "weekdays":
        return day.weekday() < 5
    if frequency == "weekly":
        return day.weekday() == 0
    return True


def next_digest(
    now: datetime,
    delivery_time: str,
    timezone: str,
    frequency: Frequency,
    lead_minutes: int = 45,
) -> NextDigest:
    """The first run strictly after `now`."""
    tz = ZoneInfo(timezone)
    hour, minute = (int(p) for p in delivery_time.split(":"))
    local_today = now.astimezone(tz).date()
    for offset in range(0, 9):
        day = local_today + timedelta(days=offset)
        if not allowed(day, frequency):
            continue
        deliver = datetime.combine(day, time(hour, minute), tzinfo=tz).astimezone(UTC)
        run_at = deliver - timedelta(minutes=lead_minutes)
        if run_at > now:
            return NextDigest(run_at=run_at, deliver_at=deliver, digest_date=day)
    raise AssertionError("unreachable: every frequency has an allowed day within 8 days")


def local_date(now: datetime, timezone: str) -> date:
    return now.astimezone(ZoneInfo(timezone)).date()
