from typing import Annotated, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import ClockDep, CurrentUser, DbDep, SettingsDep
from app.core.errors import NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.base import to_object_id
from app.db.repositories.digests import DigestRepository
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.models.match import MatchStatus
from app.schemas.matches import (
    MatchCardOut,
    MatchDetailOut,
    MatchPageOut,
    MatchStatsOut,
    MatchStatusIn,
    TrackerOut,
)
from app.services.matches import MatchService

router = APIRouter(prefix="/matches", tags=["matches"])


def _service(db: DbDep, clock: ClockDep, settings: SettingsDep) -> MatchService:
    return MatchService(
        matches=MatchRepository(db, clock),
        jobs=JobRepository(db, clock),
        resumes=TailoredResumeRepository(db, clock),
        feedback=FeedbackRepository(db, clock),
        digests=DigestRepository(db, clock),
        runs=AgentRunRepository(db, clock),
        settings=settings,
        clock=clock,
    )


ServiceDep = Annotated[MatchService, Depends(_service)]


def match_oid(match_id: str) -> ObjectId:
    oid = to_object_id(match_id)
    if oid is None:
        raise NotFoundError("match")
    return oid


@router.get("", response_model=MatchPageOut)
async def list_matches(
    user: CurrentUser,
    service: ServiceDep,
    date: Annotated[
        str | None, Query(pattern=r"^(today|\d{4}-\d{2}-\d{2})$", description="local date")
    ] = None,
    status: Annotated[
        list[MatchStatus] | None,
        Query(description="Repeat to match any of several statuses"),
    ] = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> MatchPageOut:
    """Best first. `jobs_checked` is for "Out of N new jobs checked overnight"."""
    return await service.list(
        user, date=date, status=status, min_score=min_score, cursor=cursor, limit=limit
    )


@router.get("/stats", response_model=MatchStatsOut)
async def match_stats(
    user: CurrentUser,
    service: ServiceDep,
    range: Annotated[Literal["week"], Query()] = "week",
) -> MatchStatsOut:
    """Last 7 days. est_hours_saved = sent × 8 min + tailored × 25 min (settings)."""
    return await service.stats(user.oid)


@router.get("/tracker", response_model=TrackerOut)
async def get_tracker(user: CurrentUser, service: ServiceDep) -> TrackerOut:
    """Application tracker board (S67): Recommended → Saved → Applied → Interviewing →
    Offer / Rejected, with follow-up nudges 7 days after applying."""
    return await service.tracker(user.oid)


@router.post("/{match_id}/nudge/dismiss", status_code=204)
async def dismiss_nudge(match_id: str, user: CurrentUser, service: ServiceDep) -> Response:
    """Done following up (or not going to): hide the nudge for this application."""
    await service.dismiss_nudge(user.oid, match_oid(match_id))
    return Response(status_code=204)


@router.get("/{match_id}", response_model=MatchDetailOut)
async def get_match(match_id: str, user: CurrentUser, service: ServiceDep) -> MatchDetailOut:
    return await service.detail(user.oid, match_oid(match_id))


@router.post("/{match_id}/status", response_model=MatchCardOut)
async def set_match_status(
    match_id: str, body: MatchStatusIn, user: CurrentUser, service: ServiceDep
) -> MatchCardOut:
    oid = match_oid(match_id)
    match = await service.set_status(user.oid, oid, body.status)
    return (await service.cards(user.oid, [match]))[0]
