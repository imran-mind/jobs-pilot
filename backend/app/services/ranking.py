"""Rank and cap (product rule 5): only jobs at or above the bar, up to the max. Never pad."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Protocol


class Scored(Protocol):
    @property
    def score(self) -> int: ...

    @property
    def posted_at(self) -> datetime | None: ...


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def rank_and_cap[S: Scored](scored: Sequence[S], threshold: int, max_n: int) -> list[S]:
    """Score desc, then most recent first. Returns fewer than `max_n` (or none) rather than
    letting a job below the threshold in."""
    passing = [s for s in scored if s.score >= threshold]
    passing.sort(key=lambda s: (s.score, s.posted_at or _EPOCH), reverse=True)
    return passing[: max(0, max_n)]
