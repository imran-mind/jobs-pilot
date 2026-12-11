"""Test-only endpoints. Mounted only when ENV=test (asserted by a unit test)."""

from datetime import timedelta

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app.api.deps import AuthServiceDep, ClockDep, CurrentUser, DbDep, SettingsDep
from app.api.v1.auth import set_session_cookie
from app.api.v1.matches import match_oid
from app.core.errors import NotFoundError
from app.db.repositories.matches import MatchRepository
from app.schemas.auth import SignInOut, TestLoginIn
from app.services.auth import next_path_for

router = APIRouter(prefix="/test", tags=["test"])


@router.post("/login", response_model=SignInOut)
async def test_login(
    body: TestLoginIn,
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> SignInOut:
    user, _ = await auth.users.get_or_create(body.email, auth.default_timezone())
    token = await auth.create_session(user.oid, request.headers.get("user-agent"))
    set_session_cookie(response, token, settings)
    return SignInOut(next=next_path_for(user))


class BackdateAppliedIn(BaseModel):
    match_id: str
    days: int = Field(ge=0, le=365)


@router.post("/backdate-applied", status_code=204)
async def backdate_applied(
    body: BackdateAppliedIn, user: CurrentUser, db: DbDep, clock: ClockDep
) -> Response:
    """e2e: pretend the user applied N days ago (follow-up nudges need a week to pass)."""
    when = clock.now() - timedelta(days=body.days)
    if not await MatchRepository(db, clock).set_applied_at(
        user.oid, match_oid(body.match_id), when
    ):
        raise NotFoundError("match")
    return Response(status_code=204)
