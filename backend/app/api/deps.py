"""Request-scoped dependencies shared by routers."""

from typing import Annotated

from fastapi import Depends, Request

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.config import Settings
from app.core.clock import Clock
from app.core.errors import UnauthorizedError
from app.db.client import Db, get_db
from app.db.repositories.users import LoginCodeRepository, SessionRepository, UserRepository
from app.email.base import EmailSender
from app.models.user import User
from app.services.auth import AuthService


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
AgentDeps = Annotated[Deps, Depends(get_deps)]
