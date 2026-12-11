"""Test-only endpoints. Mounted only when ENV=test (asserted by a unit test)."""

from fastapi import APIRouter, Request, Response

from app.api.deps import AuthServiceDep, SettingsDep
from app.api.v1.auth import set_session_cookie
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
