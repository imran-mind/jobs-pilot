from fastapi import APIRouter, Request, Response, status

from app.api.deps import AuthServiceDep, SettingsDep, rate_limit
from app.config import Settings
from app.core.client_ip import client_ip
from app.schemas.auth import OtpRequestIn, OtpVerifyIn, SignInOut

router = APIRouter(prefix="/auth", tags=["auth"])


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.uses_https,
        samesite="lax",
        path="/",
    )


@router.post("/otp/request", status_code=status.HTTP_204_NO_CONTENT)
async def request_otp(
    body: OtpRequestIn, request: Request, auth: AuthServiceDep, settings: SettingsDep
) -> Response:
    await auth.request_code(body.email, client_ip(request, settings.trusted_proxy_hops))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/otp/verify",
    response_model=SignInOut,
    dependencies=[rate_limit("verify_code", per_user=False)],
)
async def verify_otp(
    body: OtpVerifyIn,
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> SignInOut:
    result = await auth.verify_code(body.email, body.code, request.headers.get("user-agent"))
    set_session_cookie(response, result.token, settings)
    return SignInOut(next=result.next_path)


@router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(request: Request, auth: AuthServiceDep, settings: SettingsDep) -> Response:
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await auth.sign_out(token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return response
