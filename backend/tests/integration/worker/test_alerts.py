from typing import Any

import pytest
from bson import ObjectId
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.digest.graph import start_digest
from app.agents.runner import AgentRunner
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.users import UserRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures
from app.services.instant_alerts import send_instant_alerts
from app.worker.jobs.ingest import ingest_once
from tests.integration.matching.conftest import RaviFactory, make_ravi, pool_deps

__all__ = ["make_ravi", "pool_deps"]

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


@pytest.fixture
def outbox(pool_deps: Deps) -> FakeEmailSender:
    assert isinstance(pool_deps.email, FakeEmailSender)
    return pool_deps.email


async def user(
    deps: Deps, make_ravi: RaviFactory, status: str = "active", **prefs: Any
) -> ObjectId:
    uid: ObjectId = await make_ravi(**prefs)
    await UserRepository(deps.db, deps.clock).coll.insert_one(
        {
            "_id": uid,
            "email": f"alert.{uid}@example.com",
            "name": "Ravi Menon",
            "timezone": "Asia/Kolkata",
            "agent": {"status": status},
        }
    )
    return uid


async def all_jobs(deps: Deps) -> list[ObjectId]:
    return [ObjectId(str(d["_id"])) async for d in deps.db["jobs"].find({}, {"_id": 1})]


async def test_alert_sent_once_and_never_repeated_in_the_digest(
    pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await user(pool_deps, make_ravi, instant_alerts_enabled=True)
    await user(pool_deps, make_ravi)  # not opted in
    await user(pool_deps, make_ravi, status="paused", instant_alerts_enabled=True)

    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 1
    (email,) = outbox.sent
    assert email.to == f"alert.{uid}@example.com"
    assert email.subject == "95% match, just posted: Senior Backend Engineer, Payments"
    assert "above your 90% alert bar" in email.text
    assert "It won't be in the digest again." in email.text
    assert email.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"

    matches = MatchRepository(pool_deps.db, pool_deps.clock)
    alerted = [m for m in await matches.list_for_user(uid) if m.alerted_at is not None]
    assert len(alerted) == 1 and alerted[0].status == "sent" and alerted[0].score == 95
    # Only jobs clearing the digest bar were kept as matches (normal rules, not paste mode).
    assert all(
        m.score >= 60 and "fail" not in m.filters.values() for m in await matches.list_for_user(uid)
    )

    # The same jobs again: nothing new to alert.
    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 0

    # The next digest leaves the alerted job out.
    runner = AgentRunner(pool_deps, InMemorySaver())
    run = await runner.wait((await start_digest(runner, uid, "2026-12-11", wait=True)).oid)
    assert run.status == "succeeded", run.error
    digest = outbox.sent[-1]
    assert digest.subject.endswith("· Fri, 11 Dec")
    assert "Senior Backend Engineer, Payments" not in digest.text
    assert len(outbox.sent) == 2


async def test_daily_cap_of_three(
    pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await user(pool_deps, make_ravi, instant_alerts_enabled=True, alert_threshold=80)
    matches = MatchRepository(pool_deps.db, pool_deps.clock)
    # Two alerts already went out today (Asia/Kolkata).
    for _ in range(2):
        await matches.coll.insert_one(
            {
                "user_id": uid,
                "job_id": ObjectId(),
                "status": "sent",
                "alerted_at": pool_deps.clock.now(),
                "score": 99,
            }
        )
    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 1
    assert outbox.sent[0].subject.startswith("95% match")  # the best one fills the last slot
    await matches.coll.insert_one(
        {
            "user_id": uid,
            "job_id": ObjectId(),
            "status": "sent",
            "alerted_at": pool_deps.clock.now(),
        }
    )
    # Cap reached: nothing, not even scoring.
    before = await matches.coll.count_documents({"user_id": uid})
    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 0
    assert await matches.coll.count_documents({"user_id": uid}) == before
    # Next local day the cap resets.
    pool_deps.clock.advance(days=1)  # type: ignore[attr-defined]
    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 1
    assert outbox.sent[-1].subject.startswith("80% match")


class BrokenEmail(FakeEmailSender):
    async def send(self, *args: Any, **kwargs: Any) -> str:
        raise RuntimeError("smtp down")


async def test_failed_send_leaves_the_job_for_the_digest(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    uid = await user(pool_deps, make_ravi, instant_alerts_enabled=True)
    pool_deps.email = BrokenEmail()
    assert await send_instant_alerts(pool_deps, await all_jobs(pool_deps)) == 0
    top = [m for m in await MatchRepository(pool_deps.db).list_for_user(uid) if m.score == 95]
    assert top and top[0].status == "new" and top[0].alerted_at is None


async def test_ingestion_triggers_alerts_for_new_jobs_only(
    pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await user(pool_deps, make_ravi, instant_alerts_enabled=True)
    # Nothing new since the pool was ingested: no alerts.
    pool_deps.clock.advance(minutes=5)  # type: ignore[attr-defined]
    await ingest_once(pool_deps)
    assert outbox.sent == []
    # The same postings reappear as new jobs (e.g. first seen by this ingestion).
    await pool_deps.db["jobs"].delete_many({})
    pool_deps.clock.advance(minutes=5)  # type: ignore[attr-defined]
    run = await ingest_once(pool_deps)
    assert run is not None and run.status == "succeeded"
    assert (
        len(await JobRepository(pool_deps.db, pool_deps.clock).new_since(pool_deps.clock.now())) > 0
    )
    assert [e.to for e in outbox.sent] == [f"alert.{uid}@example.com"]
