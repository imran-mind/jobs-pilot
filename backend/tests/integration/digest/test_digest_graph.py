from typing import Any

import pytest
from bson import ObjectId
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.digest.graph import start_digest
from app.agents.runner import AgentRunner
from app.core.clock import FixedClock
from app.db.repositories.digests import DigestRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.db.repositories.users import UserRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures, register_fixture
from tests.integration.matching.conftest import RaviFactory

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


@pytest.fixture
def runner(pool_deps: Deps) -> AgentRunner:
    return AgentRunner(pool_deps, InMemorySaver())


@pytest.fixture
def outbox(pool_deps: Deps) -> FakeEmailSender:
    assert isinstance(pool_deps.email, FakeEmailSender)
    return pool_deps.email


async def active_ravi(deps: Deps, make_ravi: RaviFactory, **prefs: Any) -> ObjectId:
    uid: ObjectId = await make_ravi(**prefs)
    users = UserRepository(deps.db, deps.clock)
    await users.coll.insert_one(
        {
            "_id": uid,
            "email": f"ravi.{uid}@example.com",
            "name": "Ravi Menon",
            "timezone": "Asia/Kolkata",
            "agent": {"status": "active"},
        }
    )
    return uid


async def run(runner: AgentRunner, uid: ObjectId, day: str = "2026-12-11") -> Any:
    started = await start_digest(runner, uid, day, wait=True)
    return await runner.wait(started.oid)


async def test_run_sends_one_email_with_capped_jobs_above_bar(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await active_ravi(pool_deps, make_ravi, max_jobs_per_digest=5, tailor_top_k=2)
    result = await run(runner, uid)
    assert result.status == "succeeded", result.error
    assert result.stats["status"] == "sent" and result.stats["sent"] == 3
    assert result.stats["tailored"] == 2 and result.stats["jobs_checked"] == 9
    assert len(outbox.sent) == 1
    email = outbox.sent[0]
    assert email.subject == "3 jobs worth your time · Fri, 11 Dec"
    assert "Morning, Ravi. We checked 9 new jobs. These 3 cleared your 60% bar." in email.text
    assert "Tailored resumes are ready for the top 2." in email.text
    assert "Fewer than your usual 5, on purpose" in email.text
    assert "Skills worth a look" not in email.text  # Monday digests only
    assert email.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert email.text.count("Tailored resume: ") == 2
    assert email.text.count("Good fit: http") == 3

    digest = await DigestRepository(pool_deps.db).for_date(uid, "2026-12-11")
    assert digest is not None and digest.status == "sent" and len(digest.match_ids) == 3
    matches = await MatchRepository(pool_deps.db).get_many(uid, digest.match_ids)
    assert all(m.status == "sent" and m.sent_in_digest_id == digest.oid for m in matches)
    assert all(m.score >= 60 for m in matches)
    assert [m.score for m in matches] == sorted((m.score for m in matches), reverse=True)


async def test_second_run_same_day_sends_nothing(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await active_ravi(pool_deps, make_ravi, tailored_resumes_enabled=False)
    assert (await run(runner, uid)).stats["status"] == "sent"
    again = await run(runner, uid)
    assert again.status == "succeeded" and again.stats["status"] == "already_done"
    assert len(outbox.sent) == 1


async def test_cap_and_no_tailoring_when_disabled(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await active_ravi(pool_deps, make_ravi, tailored_resumes_enabled=False)
    result = await run(runner, uid)
    assert result.stats["tailored"] == 0
    assert "Tailored resume:" not in outbox.sent[0].text
    assert await TailoredResumeRepository(pool_deps.db).coll.count_documents({"user_id": uid}) == 0


async def test_empty_pool_skips_without_email_then_nudges_once_a_week(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    uid = await active_ravi(pool_deps, make_ravi, match_threshold=99)
    clock = pool_deps.clock
    assert isinstance(clock, FixedClock)
    for n, day in enumerate(["2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14"], 1):
        result = await run(runner, uid, day)
        assert result.stats["status"] == "skipped_empty"
        assert result.stats["empty_streak"] == n
        clock.advance(days=1)
    digest = await DigestRepository(pool_deps.db).for_date(uid, "2026-12-11")
    assert digest is not None and digest.status == "skipped_empty" and digest.jobs_checked == 9
    # Never padded: no digest email at all, one nudge on day 3, none on day 4 (rate limit).
    assert [e.subject for e in outbox.sent] == ["Nothing cleared your 99% bar for 3 days"]
    assert "Lower the bar: http" in outbox.sent[0].text


async def test_tailoring_failure_still_sends(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    def boom(_: Any) -> dict[str, Any]:
        raise RuntimeError("model unavailable")

    register_fixture("tailoring.rewrite", boom)
    uid = await active_ravi(pool_deps, make_ravi, tailor_top_k=1)
    result = await run(runner, uid)
    assert result.stats["status"] == "sent" and result.stats["tailor_failed"] == 1
    assert len(outbox.sent) == 1 and "Tailored resume:" not in outbox.sent[0].text


async def test_monday_digest_has_skill_gap_section(
    runner: AgentRunner, pool_deps: Deps, make_ravi: RaviFactory, outbox: FakeEmailSender
) -> None:
    from app.db.repositories.insights import SkillInsightRepository
    from app.models.insights import SkillGap, SkillInsight

    uid = await active_ravi(pool_deps, make_ravi, max_jobs_per_digest=5)
    line = "Cassandra appears in 60% of jobs you liked and isn't on your profile."
    await SkillInsightRepository(pool_deps.db, pool_deps.clock).save(
        SkillInsight(
            user_id=uid,
            week_start="2026-12-07",
            jobs_considered=5,
            gaps=[
                SkillGap(skill="Cassandra", canonical="cassandra", count=3, share=0.6, message=line)
            ],
        )
    )
    monday = await run(runner, uid, "2026-12-14")
    assert monday.stats["status"] == "sent", monday.stats
    assert f"Skills worth a look this week\n- {line}" in outbox.sent[-1].text
