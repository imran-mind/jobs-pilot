from starlette.requests import Request


def client_ip(request: Request, trusted_hops: int = 0) -> str | None:
    """The caller's IP for rate limits and logs.

    The left of X-Forwarded-For is whatever the client sent, so it can't be trusted. Each of our
    `trusted_hops` proxies appends the address it saw, so the client is the entry that many
    places from the right. With no trusted proxies, the peer address is used.
    """
    peer = request.client.host if request.client else None
    if trusted_hops <= 0:
        return peer
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(parts) >= trusted_hops:
        return parts[-trusted_hops]
    return parts[0] if parts else peer
