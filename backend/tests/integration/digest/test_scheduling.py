from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId

from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.users import UserRepository
from app.models.preferences import PreferencesContent
from app.worker.scheduling import DbDigestScheduler

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)  # Fri 05:30 IST


async def make_user(db: Db, clock: FixedClock, status: str = "active", **prefs: object) -> ObjectId:
    users = UserRepository(db, clock)
    user, _ = await users.get_or_create(f"{ObjectId()}@example.com", "Asia/Kolkata")
    await users.set_fields(user.oid, {"agent.status": status})
    await PreferencesRepository(db, clock).upsert(
        user.oid, PreferencesContent.model_validate({"delivery_time": "08:00", **prefs})
    )
    return user.oid


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def sched(db: Db, clock: FixedClock, test_settings: Settings) -> DbDigestScheduler:
    return DbDigestScheduler(db, clock, test_settings)


async def test_activate_schedules_and_pause_clears(
    db: Db, clock: FixedClock, sched: DbDigestScheduler
) -> None:
    uid = await make_user(db, clock)
    await sched.schedule_user(uid)
    user = await UserRepository(db).get(uid)
    assert user is not None
    assert user.agent.next_run_at == datetime(2026, 12, 11, 1, 45, tzinfo=UTC)
    assert user.agent.next_digest_date == "2026-12-11"

    await UserRepository(db).set_fields(uid, {"agent.status": "paused"})
    await sched.schedule_user(uid)  # a paused user is never scheduled
    user = await UserRepository(db).get(uid)
    assert user is not None and user.agent.next_run_at is None


async def test_preferences_change_reschedules(
    db: Db, clock: FixedClock, sched: DbDigestScheduler
) -> None:
    uid = await make_user(db, clock)
    await sched.schedule_user(uid)
    await PreferencesRepository(db, clock).upsert(
        uid, PreferencesContent(delivery_time="07:00", frequency="weekly")
    )
    await sched.schedule_user(uid)
    user = await UserRepository(db).get(uid)
    assert user is not None and user.agent.next_digest_date == "2026-12-14"  # Monday
    assert user.agent.next_digest_at == datetime(2026, 12, 14, 1, 30, tzinfo=UTC)


async def test_claim_due_once_and_moves_to_next_slot(
    db: Db, clock: FixedClock, sched: DbDigestScheduler, test_settings: Settings
) -> None:
    uid = await make_user(db, clock)
    paused = await make_user(db, clock, status="paused")
    await sched.schedule_user(uid)
    assert await sched.claim_due() == []  # not due yet
    clock.advance(hours=1, minutes=46)
    due = await sched.claim_due()
    assert [(d.user_id, d.digest_date) for d in due] == [(uid, "2026-12-11")]
    other_worker = DbDigestScheduler(db, clock, test_settings)
    assert await other_worker.claim_due() == []  # already claimed
    user = await UserRepository(db).get(uid)
    assert user is not None and user.agent.next_digest_date == "2026-12-12"
    assert paused not in [d.user_id for d in due]


async def test_missed_run_is_skipped_not_sent_late(
    db: Db, clock: FixedClock, sched: DbDigestScheduler
) -> None:
    uid = await make_user(db, clock)
    await sched.schedule_user(uid)
    clock.advance(hours=12)
    assert await sched.claim_due() == []
    user = await UserRepository(db).get(uid)
    assert user is not None and user.agent.next_digest_date == "2026-12-12"


async def test_reschedule_all_resumes_expired_pauses(
    db: Db, clock: FixedClock, sched: DbDigestScheduler
) -> None:
    uid = await make_user(db, clock, status="paused")
    await UserRepository(db).set_fields(uid, {"agent.paused_until": NOW - timedelta(minutes=1)})
    still = await make_user(db, clock, status="paused")
    await UserRepository(db).set_fields(still, {"agent.paused_until": NOW + timedelta(days=3)})
    assert await sched.reschedule_all() == 1
    resumed = await UserRepository(db).get(uid)
    assert resumed is not None and resumed.agent.status == "active"
    assert resumed.agent.next_run_at is not None
    held = await UserRepository(db).get(still)
    assert held is not None and held.agent.status == "paused" and held.agent.next_run_at is None
