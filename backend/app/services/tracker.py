"""Application tracker (S67, vision §5.4): a Kanban over the user's matches.

Recommended → Saved → Applied → Interviewing → Offer / Rejected. Columns are views of
`matches.status`; moving a card sets the status. Applying (from the board, the app or the
email link) stamps `applied_at` once; a follow-up nudge is due NUDGE_AFTER later until the
user moves on or dismisses it.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.models.match import Match

NUDGE_AFTER = timedelta(days=7)


@dataclass(frozen=True)
class Column:
    id: str
    label: str
    statuses: tuple[str, ...]
    move_to: str  # status set when a card is dropped here


COLUMNS: tuple[Column, ...] = (
    Column("recommended", "Recommended", ("new", "sent"), "new"),
    Column("saved", "Saved", ("saved",), "saved"),
    Column("applied", "Applied", ("applied",), "applied"),
    Column("interviewing", "Interviewing", ("interviewing",), "interviewing"),
    Column("offer", "Offer", ("offer",), "offer"),
    Column("rejected", "Rejected", ("rejected",), "rejected"),
)
BOARD_STATUSES = tuple(s for c in COLUMNS for s in c.statuses)


def column_for(status: str) -> str | None:
    return next((c.id for c in COLUMNS if status in c.statuses), None)


def nudge_due_at(match: Match) -> datetime | None:
    """When to suggest a follow-up: 7 days after applying, while still in 'applied'."""
    if match.status != "applied" or match.applied_at is None or match.nudge_dismissed_at:
        return None
    return match.applied_at + NUDGE_AFTER


def nudge_due(match: Match, now: datetime) -> bool:
    due = nudge_due_at(match)
    return due is not None and now >= due


def nudge_text(company: str, applied_at: datetime, now: datetime) -> str:
    days = max(1, (now - applied_at).days)
    return f"You applied to {company} {days} days ago. Consider a short follow-up."
