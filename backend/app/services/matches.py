"""Matches for the web app: cards, detail, status, weekly stats (docs/api.md)."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from bson import ObjectId

from app.config import Settings
from app.core.clock import Clock
from app.core.errors import NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.digests import DigestRepository
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.models.job import Job
from app.models.match import Match
from app.models.user import User
from app.schemas.matches import (
    MatchCardOut,
    MatchDetailOut,
    MatchJobDetailOut,
    MatchJobOut,
    MatchPageOut,
    MatchStatsOut,
    TailoredSummaryOut,
    TrackerCardOut,
    TrackerColumnOut,
    TrackerOut,
)
from app.services import tracker

STATUSES = ("new", "sent", "saved", "applied", "interviewing", "offer", "rejected", "dismissed")


def job_out(job: Job) -> MatchJobOut:
    return MatchJobOut(
        id=job.id_str,
        title=job.title,
        company=job.company,
        location=job.locations[0].raw if job.locations else None,
        work_mode=job.work_mode,
        salary=job.salary,
        posted_at=job.posted_at,
        apply_url=job.apply_url,
        source=job.source,
    )


def card(match: Match, job: Job, has_tailored: bool) -> MatchCardOut:
    return MatchCardOut(
        id=match.id_str,
        score=match.score,
        job=job_out(job),
        why_fits=match.why_fits,
        gaps=match.gaps,
        status=match.status,
        has_tailored_resume=has_tailored,
        created_at=match.created_at,
    )


def local_day_bounds(day: str, timezone: str, now: datetime) -> tuple[datetime, datetime]:
    tz = ZoneInfo(timezone)
    local = now.astimezone(tz).date() if day == "today" else datetime.fromisoformat(day).date()
    start = datetime.combine(local, datetime.min.time(), tzinfo=tz)
    return start, start + timedelta(days=1)


class MatchService:
    def __init__(
        self,
        matches: MatchRepository,
        jobs: JobRepository,
        resumes: TailoredResumeRepository,
        feedback: FeedbackRepository,
        digests: DigestRepository,
        runs: AgentRunRepository,
        settings: Settings,
        clock: Clock,
    ) -> None:
        self.matches = matches
        self.jobs = jobs
        self.resumes = resumes
        self.feedback = feedback
        self.digests = digests
        self.runs = runs
        self.settings = settings
        self.clock = clock

    async def _tailored_ids(self, user_id: ObjectId, match_ids: list[ObjectId]) -> set[ObjectId]:
        out: set[ObjectId] = set()
        for mid in match_ids:
            doc = await self.resumes.get_for_match(user_id, mid)
            if doc is not None and doc.status in ("ready", "fallback"):
                out.add(mid)
        return out

    async def cards(self, user_id: ObjectId, matches: list[Match]) -> list[MatchCardOut]:
        jobs = {j.oid: j for j in await self.jobs.get_many([m.job_id for m in matches])}
        tailored = await self._tailored_ids(user_id, [m.oid for m in matches])
        return [card(m, jobs[m.job_id], m.oid in tailored) for m in matches if m.job_id in jobs]

    async def tracker(self, user_id: ObjectId, limit: int = 300) -> TrackerOut:
        now = self.clock.now()
        matches = await self.matches.tracker(user_id, tracker.BOARD_STATUSES, limit)
        by_id = {m.oid: m for m in matches}
        columns = {
            c.id: TrackerColumnOut(id=c.id, label=c.label, move_to=c.move_to, items=[])
            for c in tracker.COLUMNS
        }
        nudges = 0
        for card_out in await self.cards(user_id, matches):
            m = by_id[ObjectId(card_out.id)]
            nudge = None
            if tracker.nudge_due(m, now):
                assert m.applied_at is not None
                nudge = tracker.nudge_text(card_out.job.company, m.applied_at, now)
                nudges += 1
            col = tracker.column_for(m.status)
            if col:
                columns[col].items.append(
                    TrackerCardOut(**card_out.model_dump(), applied_at=m.applied_at, nudge=nudge)
                )
        return TrackerOut(columns=list(columns.values()), nudges=nudges)

    async def dismiss_nudge(self, user_id: ObjectId, match_id: ObjectId) -> None:
        if await self.matches.dismiss_nudge(user_id, match_id) is None:
            raise NotFoundError("match")

    async def jobs_checked(self, user_id: ObjectId) -> int | None:
        digest = await self.digests.latest(user_id)
        if digest is not None and digest.status != "pending":
            return digest.jobs_checked
        run = await self.runs.latest_for_user(user_id, "matching")
        if run is not None and "candidates" in run.stats:
            return int(run.stats["candidates"])
        return None

    async def list(
        self,
        user: User,
        *,
        date: str | None,
        status: Sequence[str] | None,
        min_score: int | None,
        cursor: str | None,
        limit: int,
    ) -> MatchPageOut:
        start = end = None
        if date:
            start, end = local_day_bounds(date, user.timezone, self.clock.now())
        statuses = list(status) if status else None
        items, next_cursor = await self.matches.page(
            user.oid,
            statuses=statuses,
            min_score=min_score,
            created_from=start,
            created_to=end,
            cursor=cursor,
            limit=limit,
        )
        return MatchPageOut(
            items=await self.cards(user.oid, items),
            next_cursor=next_cursor,
            jobs_checked=await self.jobs_checked(user.oid),
        )

    async def detail(self, user_id: ObjectId, match_id: ObjectId) -> MatchDetailOut:
        match = await self.matches.get(user_id, match_id)
        if match is None:
            raise NotFoundError("match")
        job = await self.jobs.get(match.job_id)
        if job is None:
            raise NotFoundError("job")
        tailored = await self.resumes.get_for_match(user_id, match_id)
        feedback = await self.feedback.for_match(user_id, match_id)
        base = card(match, job, tailored is not None and tailored.status in ("ready", "fallback"))
        return MatchDetailOut(
            **base.model_dump(exclude={"job"}),
            job=MatchJobDetailOut(
                **job_out(job).model_dump(),
                url=job.url,
                description_text=job.description_text,
                company_info=job.company_info,
            ),
            breakdown=match.breakdown,
            requirements=match.requirements,
            filters=dict(match.filters),
            filter_notes=match.filter_notes,
            profile_version=match.profile_version,
            tailored_resume=(
                TailoredSummaryOut(status=tailored.status, changes=len(tailored.changes))
                if tailored
                else None
            ),
            feedback=[f.kind for f in feedback],
        )

    async def set_status(self, user_id: ObjectId, match_id: ObjectId, status: str) -> Match:
        match = await self.matches.get(user_id, match_id)
        if match is None:
            raise NotFoundError("match")
        if status == "new" and match.sent_in_digest_id is not None:
            status = "sent"  # undo goes back to where the match was
        updated = await self.matches.set_status(user_id, match_id, status)
        assert updated is not None
        return updated

    async def stats(self, user_id: ObjectId) -> MatchStatsOut:
        since = self.clock.now() - timedelta(days=7)
        sent = await self.matches.count_sent_since(user_id, since)
        applied = await self.matches.count_applied_since(user_id, since)
        good_fit = await self.feedback.count_since(user_id, "good_fit", since)
        tailored = await self.resumes.count_done_since(user_id, since)
        minutes = (
            sent * self.settings.minutes_saved_per_sent_job
            + tailored * self.settings.minutes_saved_per_tailored_resume
        )
        return MatchStatsOut(
            sent=sent,
            applied=applied,
            good_fit=good_fit,
            tailored=tailored,
            est_hours_saved=round(minutes / 60, 1),
        )
