import httpx
import pytest
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.insights import SkillInsightRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.models.feedback import Feedback
from app.models.job import JDAnalysis, NormalizedJob, SkillRef
from app.models.match import Match, MatchBreakdown
from app.services.skill_insights import insights_tick
from tests.helpers import ravi_profile_content

pytestmark = pytest.mark.integration

# Ravi's profile has Java, Kafka, Go, Kubernetes, AWS… but not Cassandra or Terraform.
JOBS = [
    ["Java", "Kafka", "Cassandra"],
    ["Go", "Cassandra", "Terraform"],
    ["Java", "Cassandra", "Terraform"],
    ["Rust", "Elixir"],  # disliked: never counts
]


def ref(name: str) -> SkillRef:
    return SkillRef(name=name, canonical=name.lower())


async def seed(db: Db, clock: FixedClock, uid: ObjectId) -> list[ObjectId]:
    await ProfileRepository(db, clock).save_new_version(
        uid, await ravi_profile_content(), "test", None
    )
    jobs, matches = JobRepository(db, clock), MatchRepository(db, clock)
    ids: list[ObjectId] = []
    for i, skills in enumerate(JOBS):
        job, _ = await jobs.upsert_from_source(
            NormalizedJob(
                source="fixtures",
                source_job_id=f"gap-{uid}-{i}",
                url=f"https://jobs.example.com/gap/{i}",
                apply_url=f"https://jobs.example.com/gap/{i}/apply",
                title=f"Backend Engineer {i}",
                title_normalized=f"backend engineer {i}",
                company=f"Company {i}",
                company_normalized=f"company {i}",
                description_text="Backend work.",
            )
        )
        await jobs.set_analysis(job.oid, JDAnalysis(must_have_skills=[ref(s) for s in skills]))
        m = await matches.upsert_scored(
            Match(
                user_id=uid,
                job_id=job.oid,
                profile_version=1,
                score=80,
                breakdown=MatchBreakdown(skills=80, seniority=80, domain=80, semantic=80),
            )
        )
        ids.append(m.oid)
    return ids


async def feedback(db: Db, clock: FixedClock, uid: ObjectId, mid: ObjectId, kind: str) -> None:
    match = await MatchRepository(db, clock).get(uid, mid)
    assert match is not None
    await FeedbackRepository(db, clock).record(
        Feedback(user_id=uid, match_id=mid, job_id=match.job_id, kind=kind)  # type: ignore[arg-type]
    )


async def test_api_gaps_from_liked_applied_and_tracked_jobs(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    uid = ObjectId(ravi)
    a, b, c, d = await seed(db, clock, uid)
    await feedback(db, clock, uid, a, "good_fit")
    await feedback(db, clock, uid, b, "applied")
    await MatchRepository(db, clock).set_status(uid, c, "saved")  # tracker counts too
    await feedback(db, clock, uid, d, "not_for_me")

    body = (await app_client.get("/api/v1/insights/skill-gaps")).json()
    assert body["week_start"] == "2026-12-07"  # Monday, Asia/Kolkata
    assert body["jobs_considered"] == 3 and body["min_jobs"] == 3
    assert [(g["skill"], g["count"]) for g in body["gaps"]] == [("Cassandra", 3), ("Terraform", 2)]
    assert body["gaps"][0]["message"] == (
        "Cassandra appears in 100% of jobs you liked and isn't on your profile."
    )

    # Weekly: more feedback this week doesn't change the stored insight…
    await feedback(db, clock, uid, a, "not_for_me")
    again = (await app_client.get("/api/v1/insights/skill-gaps")).json()
    assert again == body
    # …next week it is recomputed.
    clock.advance(days=7)
    nxt = (await app_client.get("/api/v1/insights/skill-gaps")).json()
    assert nxt["week_start"] == "2026-12-14" and nxt["jobs_considered"] == 2
    assert nxt["gaps"] == []  # fewer than 3 liked jobs: say nothing

    # Isolation: another user sees nothing of Ravi's.
    other = (await other_client.get("/api/v1/insights/skill-gaps")).json()
    assert other["jobs_considered"] == 0 and other["gaps"] == []


async def test_weekly_tick_computes_once_per_user_per_week(db: Db, clock: FixedClock) -> None:
    users = UserRepository(db, clock)
    uids = []
    for i, status in enumerate(["active", "active", "off"]):
        uid = ObjectId()
        await users.coll.insert_one(
            {
                "_id": uid,
                "email": f"gap{i}.ravi@example.com",
                "timezone": "Asia/Kolkata",
                "agent": {"status": status},
            }
        )
        uids.append(uid)
    a, b, c, _ = await seed(db, clock, uids[0])
    for mid in (a, b, c):
        await feedback(db, clock, uids[0], mid, "good_fit")

    assert await insights_tick(db, clock) == 2  # inactive users are skipped
    # Ravi's is settled for the week; the user without enough feedback is retried.
    assert await insights_tick(db, clock) == 1
    repo = SkillInsightRepository(db, clock)
    first = await repo.get_week(uids[0], "2026-12-07")
    assert first is not None and [g.skill for g in first.gaps] == ["Cassandra", "Terraform"]
    assert await repo.get_week(uids[2], "2026-12-07") is None

    clock.advance(days=7)
    assert await insights_tick(db, clock) == 2
    assert await repo.get_week(uids[0], "2026-12-14") is not None


async def test_insight_without_enough_feedback_is_not_frozen_for_the_week(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    a, b, c, _ = await seed(db, clock, uid)
    early = (await app_client.get("/api/v1/insights/skill-gaps")).json()
    assert early["jobs_considered"] == 0 and early["gaps"] == []
    for mid in (a, b, c):
        await feedback(db, clock, uid, mid, "good_fit")
    later = (await app_client.get("/api/v1/insights/skill-gaps")).json()
    assert later["week_start"] == early["week_start"]
    assert [g["skill"] for g in later["gaps"]] == ["Cassandra", "Terraform"]
