"""CSRF defence: mutating requests must come from our own origin (docs/api.md)."""

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.errors import envelope

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Public endpoints hit from email clients (RFC 8058 one-click unsubscribe posts with no Origin).
EXEMPT_PREFIXES = ("/api/v1/email/unsubscribe",)


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


class OriginCheckMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, allowed_origin: str) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.allowed = _origin_of(allowed_origin)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method in SAFE_METHODS or request.url.path.startswith(EXEMPT_PREFIXES):
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin is None:
            referer = request.headers.get("referer")
            origin = _origin_of(referer) if referer else None
        if origin is None or _origin_of(origin) != self.allowed:
            return JSONResponse(
                envelope("bad_origin", "Request origin not allowed"), status_code=403
            )
        return await call_next(request)
