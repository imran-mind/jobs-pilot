"""Weekly skill-gap insights (S69): one stored insight per user per week.

The worker's hourly `insights_tick` computes the current week for every active user (once,
thanks to the stored row); the Monday digest and the app read the same row, computing it on
demand if the tick hasn't reached that user yet.
"""

from dataclasses import dataclass

import structlog
from bson import ObjectId

from app.core.clock import Clock
from app.db.client import Db
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.insights import SkillInsightRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.models.insights import SkillInsight
from app.models.profile import Profile
from app.services import skills
from app.services.skill_gaps import MIN_JOBS, JobSkills, skill_gaps, week_start

log = structlog.get_logger(__name__)

POSITIVE_STATUSES = ("saved", "applied", "interviewing", "offer")
MAX_JOBS = 200


def settled(insight: SkillInsight | None) -> bool:
    return insight is not None and insight.jobs_considered >= MIN_JOBS


def profile_canonicals(profile: Profile | None) -> set[str]:
    if profile is None:
        return set()
    out = {s.canonical for s in profile.skills}
    out |= {skills.canonicalize(name) for e in profile.experiences for name in e.skills}
    return out


@dataclass
class SkillInsightService:
    db: Db
    clock: Clock

    async def _liked_jobs(self, user_id: ObjectId) -> list[JobSkills]:
        matches = MatchRepository(self.db, self.clock)
        ids = set(await FeedbackRepository(self.db, self.clock).liked_or_applied(user_id))
        picked = await matches.get_many(user_id, list(ids))
        picked += [
            m
            for m in await matches.tracker(user_id, POSITIVE_STATUSES, MAX_JOBS)
            if m.oid not in ids
        ]
        jobs = await JobRepository(self.db, self.clock).get_many(
            list({m.job_id for m in picked})[:MAX_JOBS]
        )
        out: list[JobSkills] = []
        for job in jobs:
            if job.analysis is None:
                continue
            refs = job.analysis.must_have_skills + job.analysis.nice_to_have_skills
            out.append(JobSkills(tuple((r.name, r.canonical) for r in refs)))
        return out

    async def compute(self, user_id: ObjectId, timezone: str) -> SkillInsight:
        profile = await ProfileRepository(self.db, self.clock).get_current(user_id)
        jobs = await self._liked_jobs(user_id)
        insight = SkillInsight(
            user_id=user_id,
            week_start=week_start(self.clock.now(), timezone).isoformat(),
            jobs_considered=len(jobs),
            gaps=skill_gaps(jobs, profile_canonicals(profile)),
            computed_at=self.clock.now(),
        )
        return await SkillInsightRepository(self.db, self.clock).save(insight)

    async def for_week(self, user_id: ObjectId, timezone: str) -> SkillInsight:
        """This week's insight: computed once, then fixed for the week. Until the user has
        liked enough jobs it is recomputed on each read, so a new user doesn't wait a week."""
        ws = week_start(self.clock.now(), timezone).isoformat()
        existing = await SkillInsightRepository(self.db, self.clock).get_week(user_id, ws)
        if settled(existing):
            assert existing is not None
            return existing
        return await self.compute(user_id, timezone)


async def insights_tick(db: Db, clock: Clock) -> int:
    """Compute this week's insight for every active user who doesn't have a settled one.
    Returns how many were computed."""
    service = SkillInsightService(db, clock)
    repo = SkillInsightRepository(db, clock)
    done = 0
    for user in await UserRepository(db, clock).active_users():
        ws = week_start(clock.now(), user.timezone).isoformat()
        if settled(await repo.get_week(user.oid, ws)):
            continue
        try:
            insight = await service.compute(user.oid, user.timezone)
            done += 1
            log.info(
                "insights.computed",
                user_id=str(user.oid),
                week_start=ws,
                gaps=len(insight.gaps),
                jobs=insight.jobs_considered,
            )
        except Exception as exc:  # one user's failure never stops the others
            log.error("insights.failed", user_id=str(user.oid), error=str(exc)[:300])
    return done
