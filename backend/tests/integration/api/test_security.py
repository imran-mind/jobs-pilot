import httpx
import pytest

from app.config import Settings
from app.core.clock import FixedClock
from app.main import create_app
from tests.integration.conftest import login


async def test_api_security_headers(app_client: httpx.AsyncClient) -> None:
    r = await app_client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "strict-transport-security" not in r.headers  # only in production


async def test_hsts_in_production(test_settings: Settings, clock: FixedClock) -> None:
    prod = test_settings.model_copy(update={"env": "production"})
    app = create_app(prod, clock=clock)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://api.example.com"
    ) as client:
        r = await client.get("/api/v1/health")
    assert r.headers["strict-transport-security"].startswith("max-age=")


@pytest.fixture
async def strict_client(
    test_settings: Settings, clock: FixedClock, db: object
) -> httpx.AsyncClient:
    limits = {**test_settings.rate_limits, "submit_job": "2/100/60", "verify_code": "0/2/60"}
    settings = test_settings.model_copy(update={"rate_limits": limits})
    app = create_app(settings, clock=clock)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
            headers={"Origin": settings.app_base_url},
        ) as client,
    ):
        yield client  # type: ignore[misc]


async def test_rate_limit_per_user_returns_429_envelope(
    strict_client: httpx.AsyncClient, clock: FixedClock
) -> None:
    await login(strict_client)
    body = {"description_text": "x"}  # 422 or 409 is fine: the limit counts the attempt
    for _ in range(2):
        assert (await strict_client.post("/api/v1/jobs/submit", json=body)).status_code != 429
    r = await strict_client.post("/api/v1/jobs/submit", json=body)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) > 0
    # The next window is open again.
    clock.advance(seconds=3600)
    assert (await strict_client.post("/api/v1/jobs/submit", json=body)).status_code != 429


async def test_rate_limit_per_ip_on_code_verify(strict_client: httpx.AsyncClient) -> None:
    body = {"email": "ravi.menon@example.com", "code": "000000"}
    headers = {"X-Forwarded-For": "203.0.113.7"}
    for _ in range(2):
        r = await strict_client.post("/api/v1/auth/otp/verify", json=body, headers=headers)
        assert r.status_code != 429
    r = await strict_client.post("/api/v1/auth/otp/verify", json=body, headers=headers)
    assert r.status_code == 429
    other = {"X-Forwarded-For": "198.51.100.4"}
    r2 = await strict_client.post("/api/v1/auth/otp/verify", json=body, headers=other)
    assert r2.status_code != 429
