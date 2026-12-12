"""Weekly skill-gap insights (S69)."""

from fastapi import APIRouter

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.schemas.insights import SkillGapsOut
from app.services.skill_gaps import MIN_JOBS
from app.services.skill_insights import SkillInsightService

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/skill-gaps", response_model=SkillGapsOut)
async def get_skill_gaps(user: CurrentUser, db: DbDep, clock: ClockDep) -> SkillGapsOut:
    """This week's skills that keep showing up in jobs you liked or applied to but aren't on
    your profile. Computed once a week (Monday, your timezone); empty until you've liked or
    applied to `min_jobs` jobs."""
    insight = await SkillInsightService(db, clock).for_week(user.oid, user.timezone)
    return SkillGapsOut(
        week_start=insight.week_start,
        jobs_considered=insight.jobs_considered,
        min_jobs=MIN_JOBS,
        gaps=insight.gaps,
    )
