"""Public, signed endpoints reached from emails (no session needed).

A token grants exactly one action for one user (app/auth/signing.py). Feedback links are
idempotent; GETs redirect to the web app's /feedback/thanks page.
"""

from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.api.deps import ClockDep, DbDep, SchedulerDep, SettingsDep
from app.auth.signing import FEEDBACK_ACTIONS, LinkClaims, LinkError, LinkSigner
from app.config import Settings
from app.core.clock import Clock
from app.core.errors import AppError
from app.db.client import Db
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.models.feedback import FeedbackReason
from app.services.agent import AgentService
from app.services.feedback import FeedbackService
from app.services.learning_store import LearningService
from app.services.scheduler import DigestScheduler

router = APIRouter(tags=["email links"])

TokenQ = Annotated[str, Query(min_length=10, max_length=600)]


def _thanks(settings: Settings, **params: str) -> RedirectResponse:
    url = f"{settings.app_base_url.rstrip('/')}/feedback/thanks?{urlencode(params)}"
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


def _claims(token: str, settings: Settings, clock: Clock) -> LinkClaims:
    return LinkSigner(settings, clock).verify(token)


async def _record(token: str, db: Db, settings: Settings, clock: Clock, **extra: str | None) -> str:
    claims = _claims(token, settings, clock)
    if claims.action not in FEEDBACK_ACTIONS or claims.match_id is None:
        raise LinkError("invalid_link", "This link is not valid")
    service = FeedbackService(
        FeedbackRepository(db, clock),
        MatchRepository(db, clock),
        LearningService(db, clock, settings),
    )
    await service.record(
        claims.user_id,
        claims.match_id,
        claims.action,  # type: ignore[arg-type]
        reason=extra.get("reason"),  # type: ignore[arg-type]
        channel="email",
    )
    return claims.action


@router.get("/feedback/email", response_class=RedirectResponse, status_code=303)
async def email_feedback(
    token: TokenQ, db: DbDep, settings: SettingsDep, clock: ClockDep
) -> RedirectResponse:
    """One-click feedback from the digest. Clicking twice records it once."""
    try:
        kind = await _record(token, db, settings, clock)
    except AppError as exc:  # bad, expired or stale link: show a friendly page
        return _thanks(settings, kind="expired" if exc.code == "link_expired" else "invalid")
    return _thanks(settings, kind=kind, token=token)


class EmailReasonIn(BaseModel):
    token: str
    reason: FeedbackReason


@router.post("/feedback/email/reason", status_code=204)
async def email_feedback_reason(
    body: EmailReasonIn, db: DbDep, settings: SettingsDep, clock: ClockDep
) -> None:
    """Optional reason for 'Not for me', from the public thanks page (same signed token)."""
    claims = _claims(body.token, settings, clock)
    if claims.action != "not_for_me":
        raise LinkError("invalid_link", "This link is not valid")
    await _record(body.token, db, settings, clock, reason=body.reason)


async def _pause(
    token: str, db: Db, settings: Settings, clock: Clock, scheduler: DigestScheduler
) -> Literal["unsubscribed", "paused"]:
    claims = _claims(token, settings, clock)
    if claims.action not in ("unsubscribe", "pause_week"):
        raise LinkError("invalid_link", "This link is not valid")
    users = UserRepository(db, clock)
    user = await users.get(claims.user_id)
    if user is None:
        raise LinkError("invalid_link", "This link is not valid")
    service = AgentService(
        users, ProfileRepository(db, clock), PreferencesRepository(db, clock), scheduler, clock
    )
    if user.agent.status != "draft":
        await service.pause(user, 7 if claims.action == "pause_week" else None)
    return "paused" if claims.action == "pause_week" else "unsubscribed"


@router.get("/email/unsubscribe", response_class=RedirectResponse, status_code=303)
async def unsubscribe_link(
    token: TokenQ, db: DbDep, settings: SettingsDep, clock: ClockDep, scheduler: SchedulerDep
) -> RedirectResponse:
    """'Unsubscribe' pauses digests until resumed; 'Pause for a week' for 7 days."""
    try:
        kind = await _pause(token, db, settings, clock, scheduler)
    except AppError as exc:  # bad, expired or stale link: show a friendly page
        return _thanks(settings, kind="expired" if exc.code == "link_expired" else "invalid")
    return _thanks(settings, kind=kind)


@router.post("/email/unsubscribe", status_code=200)
async def unsubscribe_one_click(
    token: TokenQ, db: DbDep, settings: SettingsDep, clock: ClockDep, scheduler: SchedulerDep
) -> dict[str, str]:
    """RFC 8058 one-click unsubscribe (List-Unsubscribe-Post). No Origin check."""
    return {"status": await _pause(token, db, settings, clock, scheduler)}
