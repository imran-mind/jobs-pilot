from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ClockDep, CurrentUser, DbDep, SchedulerDep, SettingsDep
from app.core.errors import AppError
from app.db.repositories.jobs import JobRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.preferences import PreferencesContent
from app.schemas.preferences import PreferencesOut, ThresholdPoint, ThresholdPreview
from app.services import threshold_preview
from app.services.learning_store import weights_for
from app.services.preferences import PreferencesService

router = APIRouter(prefix="/preferences", tags=["preferences"])


def _service(db: DbDep, clock: ClockDep) -> PreferencesService:
    return PreferencesService(PreferencesRepository(db, clock), ProfileRepository(db, clock))


@router.get("", response_model=PreferencesOut)
async def get_preferences(user: CurrentUser, db: DbDep, clock: ClockDep) -> PreferencesOut:
    prefs, saved = await _service(db, clock).get(user.oid)
    return PreferencesOut(**prefs.model_dump(), saved=saved)


@router.put("", response_model=PreferencesOut)
async def put_preferences(
    body: PreferencesContent,
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    scheduler: SchedulerDep,
) -> PreferencesOut:
    prefs = await _service(db, clock).put(user.oid, body)
    if user.agent.status == "active":  # delivery time or frequency may have changed
        await scheduler.schedule_user(user.oid)
    return PreferencesOut(**prefs.model_dump(), saved=True)


@router.get("/threshold-preview", response_model=ThresholdPreview)
async def get_threshold_preview(
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
    threshold: Annotated[int, Query(ge=0, le=100)] = 75,
) -> ThresholdPreview:
    """Estimated jobs per day at each preset, from the last 7 days of jobs (no LLM)."""
    profile = await ProfileRepository(db, clock).get_current(user.oid)
    if profile is None:
        raise AppError("profile_required", "Build your profile first", 409)
    prefs, _ = await _service(db, clock).get(user.oid)
    weights = await weights_for(db, clock, settings, user.oid)
    scores, _ = await threshold_preview.cached_scores(
        JobRepository(db, clock), user.oid, profile, prefs, settings, clock, weights
    )
    points = sorted({*threshold_preview.PRESETS, threshold})
    return ThresholdPreview(
        threshold=threshold,
        est_jobs_per_day=threshold_preview.per_day(scores, threshold),
        by_threshold=[
            ThresholdPoint(threshold=t, est_jobs_per_day=threshold_preview.per_day(scores, t))
            for t in points
        ],
        basis="estimate",
    )
