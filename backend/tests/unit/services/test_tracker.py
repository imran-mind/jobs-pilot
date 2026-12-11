from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from app.models.match import Match, MatchBreakdown
from app.services.tracker import BOARD_STATUSES, column_for, nudge_due, nudge_due_at, nudge_text

pytestmark = pytest.mark.unit
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def m(status: str, applied_at: datetime | None = None, dismissed: datetime | None = None) -> Match:
    return Match(
        user_id=ObjectId(),
        job_id=ObjectId(),
        profile_version=1,
        score=80,
        breakdown=MatchBreakdown(skills=80, seniority=80, domain=80, semantic=80),
        status=status,  # type: ignore[arg-type]
        applied_at=applied_at,
        nudge_dismissed_at=dismissed,
    )


@pytest.mark.parametrize(
    ("status", "column"),
    [
        ("new", "recommended"),
        ("sent", "recommended"),
        ("saved", "saved"),
        ("applied", "applied"),
        ("interviewing", "interviewing"),
        ("offer", "offer"),
        ("rejected", "rejected"),
        ("dismissed", None),
    ],
)
def test_columns(status: str, column: str | None) -> None:
    assert column_for(status) == column
    assert (status in BOARD_STATUSES) == (column is not None)


@pytest.mark.parametrize(
    ("match", "now", "due"),
    [
        (m("applied", T0), T0 + timedelta(days=6, hours=23), False),
        (m("applied", T0), T0 + timedelta(days=7), True),
        (m("applied", T0), T0 + timedelta(days=30), True),
        (m("applied", T0, dismissed=T0 + timedelta(days=8)), T0 + timedelta(days=9), False),
        (m("interviewing", T0), T0 + timedelta(days=10), False),  # moved on: no nudge
        (m("applied", None), T0 + timedelta(days=10), False),
        (m("saved", T0), T0 + timedelta(days=10), False),
    ],
)
def test_nudge_schedule(match: Match, now: datetime, due: bool) -> None:
    assert nudge_due(match, now) is due


def test_nudge_time_and_text() -> None:
    assert nudge_due_at(m("applied", T0)) == T0 + timedelta(days=7)
    assert nudge_text("Northwind Pay", T0, T0 + timedelta(days=8, hours=3)) == (
        "You applied to Northwind Pay 8 days ago. Consider a short follow-up."
    )
