from starlette.requests import Request


def client_ip(request: Request) -> str | None:
    """The caller's IP: first X-Forwarded-For entry (set by our own proxy chain), else peer."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None
