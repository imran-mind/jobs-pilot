from fastapi import APIRouter, Request

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.api.v1.me import to_me
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.schemas.auth import MeOut
from app.schemas.preferences import PauseIn
from app.services.agent import AgentService
from app.services.scheduler import DigestScheduler

router = APIRouter(prefix="/agent", tags=["agent"])


def _service(request: Request, db: DbDep, clock: ClockDep) -> AgentService:
    scheduler: DigestScheduler = request.app.state.scheduler
    return AgentService(
        UserRepository(db, clock),
        ProfileRepository(db, clock),
        PreferencesRepository(db, clock),
        scheduler,
        clock,
    )


@router.post("/activate", response_model=MeOut)
async def activate(request: Request, user: CurrentUser, db: DbDep, clock: ClockDep) -> MeOut:
    return to_me(await _service(request, db, clock).activate(user))


@router.post("/pause", response_model=MeOut)
async def pause(
    body: PauseIn, request: Request, user: CurrentUser, db: DbDep, clock: ClockDep
) -> MeOut:
    return to_me(await _service(request, db, clock).pause(user, body.days))


@router.post("/resume", response_model=MeOut)
async def resume(request: Request, user: CurrentUser, db: DbDep, clock: ClockDep) -> MeOut:
    return to_me(await _service(request, db, clock).resume(user))
