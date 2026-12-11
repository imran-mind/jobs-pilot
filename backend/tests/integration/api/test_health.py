import httpx
import pytest

from app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


async def test_health_returns_status_db_and_version(app_client: httpx.AsyncClient) -> None:
    r = await app_client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body == {"status": "ok", "db": "ok", "version": "0.1.0"}


async def test_request_id_is_echoed(app_client: httpx.AsyncClient) -> None:
    r = await app_client.get("/api/v1/health", headers={"X-Request-ID": "req-123"})
    assert r.headers["X-Request-ID"] == "req-123"
    r2 = await app_client.get("/api/v1/health")
    assert len(r2.headers["X-Request-ID"]) == 32


async def test_health_reports_db_down_when_unreachable() -> None:
    settings = make_settings(
        mongodb_uri="mongodb://127.0.0.1:1/?directConnection=true", mongodb_timeout_ms=300
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        r = await c.get("/api/v1/health")
    assert r.json()["db"] == "down"
