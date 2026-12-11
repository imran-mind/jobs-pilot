from fastapi import APIRouter

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.preferences import PreferencesContent
from app.schemas.preferences import PreferencesOut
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
    body: PreferencesContent, user: CurrentUser, db: DbDep, clock: ClockDep
) -> PreferencesOut:
    prefs = await _service(db, clock).put(user.oid, body)
    return PreferencesOut(**prefs.model_dump(), saved=True)
