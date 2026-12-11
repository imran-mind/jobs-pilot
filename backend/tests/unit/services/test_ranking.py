from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest

from app.services.ranking import rank_and_cap
from tests.conftest import FIXED_NOW

pytestmark = pytest.mark.unit


@dataclass
class S:
    name: str
    score: int
    posted_at: datetime | None = None


def names(items: list[S]) -> list[str]:
    return [i.name for i in items]


def test_fewer_than_max_never_padded() -> None:
    items = [S("a", 90), S("b", 70), S("c", 40)]
    assert names(rank_and_cap(items, 75, 10)) == ["a"]


def test_exactly_threshold_included_and_capped() -> None:
    items = [S("a", 75), S("b", 80), S("c", 95), S("d", 74)]
    assert names(rank_and_cap(items, 75, 2)) == ["c", "b"]
    assert names(rank_and_cap(items, 75, 10)) == ["c", "b", "a"]


def test_ties_broken_by_recency() -> None:
    items = [
        S("old", 80, FIXED_NOW - timedelta(days=3)),
        S("none", 80, None),
        S("new", 80, FIXED_NOW),
    ]
    assert names(rank_and_cap(items, 50, 10)) == ["new", "old", "none"]


def test_empty() -> None:
    assert rank_and_cap([], 50, 10) == []
    assert rank_and_cap([S("a", 10)], 50, 10) == []
    assert rank_and_cap([S("a", 90)], 50, 0) == []
