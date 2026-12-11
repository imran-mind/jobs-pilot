from fastapi import APIRouter, Request

from app.agents.digest.graph import start_digest
from app.api.deps import ClockDep, CurrentUser, DbDep, RunnerDep, rate_limit
from app.api.v1.me import to_me
from app.core.errors import AppError
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.schemas.agent_runs import RunStarted
from app.schemas.auth import MeOut
from app.schemas.preferences import PauseIn
from app.services.agent import AgentService
from app.services.digest_schedule import local_date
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


@router.post(
    "/run-now",
    status_code=202,
    response_model=RunStarted,
    dependencies=[rate_limit("run_now")],
)
async def run_now(user: CurrentUser, runner: RunnerDep, clock: ClockDep) -> RunStarted:
    """Run today's digest now (personal/dev convenience). Same entrypoint as the schedule, so
    a second run on the same local day sends nothing."""
    if user.agent.status == "draft":
        raise AppError("agent_not_active", "Start your agent first", 409)
    run = await start_digest(runner, user.oid, local_date(clock.now(), user.timezone))
    return RunStarted(run_id=run.id_str)
