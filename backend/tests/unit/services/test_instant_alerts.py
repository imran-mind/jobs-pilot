from datetime import UTC, datetime

import pytest
from bson import ObjectId
from pydantic import ValidationError

from app.models.match import Match, MatchBreakdown
from app.models.preferences import Preferences, PreferencesContent
from app.services.instant_alerts import alert_bar, day_start, pick_alerts


def match(score: int, **kw: object) -> Match:
    return Match(
        user_id=ObjectId(),
        job_id=ObjectId(),
        profile_version=1,
        score=score,
        breakdown=MatchBreakdown(skills=score, seniority=score, domain=score, semantic=score),
        **kw,  # type: ignore[arg-type]
    )


def test_pick_best_first_within_the_remaining_daily_slots() -> None:
    ms = [match(91), match(97), match(89), match(93)]
    assert [m.score for m in pick_alerts(ms, 90, 3)] == [97, 93, 91]
    assert [m.score for m in pick_alerts(ms, 90, 1)] == [97]
    assert pick_alerts(ms, 90, 0) == []


def test_never_alerts_sent_acted_on_or_filtered_jobs() -> None:
    ms = [
        match(99, status="sent"),
        match(98, sent_in_digest_id=ObjectId()),
        match(97, alerted_at=datetime(2026, 12, 11, tzinfo=UTC)),
        match(96, status="dismissed"),
        match(95, filters={"location": "fail"}),
        match(94, filters={"location": "unknown"}),
    ]
    assert [m.score for m in pick_alerts(ms, 90, 3)] == [94]


def test_alert_bar_is_never_below_the_digest_bar() -> None:
    uid = ObjectId()
    assert alert_bar(Preferences(user_id=uid, match_threshold=75)) == 90
    assert alert_bar(Preferences(user_id=uid, match_threshold=95, alert_threshold=90)) == 95
    assert PreferencesContent().instant_alerts_enabled is False  # opt-in
    with pytest.raises(ValidationError):
        PreferencesContent(alert_threshold=70)


def test_daily_cap_counts_from_local_midnight() -> None:
    now = datetime(2026, 12, 11, 20, 0, tzinfo=UTC)  # 01:30 on 12 Dec in India
    assert day_start(now, "Asia/Kolkata").isoformat() == "2026-12-12T00:00:00+05:30"
    assert day_start(now, "UTC").isoformat() == "2026-12-11T00:00:00+00:00"
