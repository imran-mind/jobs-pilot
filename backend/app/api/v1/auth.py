from fastapi import APIRouter, Request, Response, status

from app.api.deps import AuthServiceDep, SettingsDep
from app.config import Settings
from app.schemas.auth import OtpRequestIn, OtpVerifyIn, SignInOut

router = APIRouter(prefix="/auth", tags=["auth"])


def client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_days * 86400,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


@router.post("/otp/request", status_code=status.HTTP_204_NO_CONTENT)
async def request_otp(body: OtpRequestIn, request: Request, auth: AuthServiceDep) -> Response:
    await auth.request_code(body.email, client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/otp/verify", response_model=SignInOut)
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
