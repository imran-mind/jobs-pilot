"""Per-user and per-IP rate limits for costly or abusable endpoints (S61).

Use as a FastAPI dependency: `dependencies=[Depends(limit("submit_job"))]`. Limits come from
`settings.rate_limits` ("<name>": "<n_per_user>/<n_per_ip>/<window_minutes>").
"""

from datetime import timedelta
from math import ceil

from bson import ObjectId

from app.core.errors import AppError
from app.db.repositories.rate_limits import RateLimitRepository


class RateLimited(AppError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            "rate_limited",
            "Too many requests. Try again in a little while.",
            429,
            details={"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )


def parse_rule(rule: str) -> tuple[int, int, timedelta]:
    per_user, per_ip, minutes = (int(x) for x in rule.split("/"))
    return per_user, per_ip, timedelta(minutes=minutes)


async def check(
    repo: RateLimitRepository,
    name: str,
    rule: str,
    *,
    user_id: ObjectId | None,
    ip: str | None,
) -> None:
    per_user, per_ip, window = parse_rule(rule)
    checks: list[tuple[str, int, ObjectId | None]] = []
    if user_id is not None and per_user > 0:
        checks.append((f"{name}:u:{user_id}", per_user, user_id))
    if ip and per_ip > 0:
        checks.append((f"{name}:ip:{ip}", per_ip, None))
    for key, allowed, uid in checks:
        count, end = await repo.hit(key, window, uid)
        if count > allowed:
            raise RateLimited(max(1, ceil((end - repo.clock.now()).total_seconds())))
