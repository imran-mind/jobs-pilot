"""Request-scoped dependencies shared by routers."""

from typing import Annotated, Any

from fastapi import Depends, Request

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.config import Settings
from app.core.client_ip import client_ip
from app.core.clock import Clock
from app.core.errors import UnauthorizedError
from app.db.client import Db, get_db
from app.db.files import FileStore, make_file_store
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.rate_limits import RateLimitRepository
from app.db.repositories.users import LoginCodeRepository, SessionRepository, UserRepository
from app.email.base import EmailSender
from app.models.user import User
from app.services import rate_limit as rate_limits
from app.services.auth import AuthService
from app.services.profile import ProfileService
from app.services.scheduler import DigestScheduler


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def get_email_sender_dep(request: Request) -> EmailSender:
    sender: EmailSender = request.app.state.email
    return sender


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
ClockDep = Annotated[Clock, Depends(get_clock)]
DbDep = Annotated[Db, Depends(get_db)]
EmailDep = Annotated[EmailSender, Depends(get_email_sender_dep)]


def get_auth_service(
    db: DbDep, settings: SettingsDep, clock: ClockDep, email: EmailDep
) -> AuthService:
    return AuthService(
        users=UserRepository(db, clock),
        sessions=SessionRepository(db, clock),
        codes=LoginCodeRepository(db, clock),
        email=email,
        settings=settings,
        clock=clock,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(request: Request, auth: AuthServiceDep, settings: SettingsDep) -> User:
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise UnauthorizedError()
    user = await auth.user_for_token(token)
    if user is None:
        raise UnauthorizedError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_runner(request: Request) -> AgentRunner:
    runner: AgentRunner = request.app.state.runner
    return runner


def get_deps(request: Request) -> Deps:
    deps: Deps = request.app.state.deps
    return deps


RunnerDep = Annotated[AgentRunner, Depends(get_runner)]


def get_scheduler(request: Request) -> DigestScheduler:
    scheduler: DigestScheduler = request.app.state.scheduler
    return scheduler


SchedulerDep = Annotated[DigestScheduler, Depends(get_scheduler)]
AgentDeps = Annotated[Deps, Depends(get_deps)]


def get_file_store(db: DbDep, settings: SettingsDep) -> FileStore:
    key = settings.file_encryption_key
    return make_file_store(db, key.get_secret_value() if key else None)


FileStoreDep = Annotated[FileStore, Depends(get_file_store)]


def get_profile_service(
    db: DbDep, clock: ClockDep, runner: RunnerDep, deps: AgentDeps
) -> ProfileService:
    return ProfileService(
        profiles=ProfileRepository(db, clock),
        documents=DocumentRepository(db, clock),
        runs=AgentRunRepository(db, clock),
        runner=runner,
        embeddings=deps.embeddings,
        clock=clock,
    )


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


def rate_limit(name: str, *, per_user: bool = True) -> Any:
    """Dependency enforcing `settings.rate_limits[name]` per user (if signed in) and per IP."""

    async def signed_in(
        request: Request, user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
    ) -> None:
        await rate_limits.check(
            RateLimitRepository(db, clock),
            name,
            settings.rate_limits[name],
            user_id=user.oid,
            ip=client_ip(request, settings.trusted_proxy_hops),
        )

    async def anonymous(
        request: Request, db: DbDep, clock: ClockDep, settings: SettingsDep
    ) -> None:
        await rate_limits.check(
            RateLimitRepository(db, clock),
            name,
            settings.rate_limits[name],
            user_id=None,
            ip=client_ip(request, settings.trusted_proxy_hops),
        )

    return Depends(signed_in if per_user else anonymous)
