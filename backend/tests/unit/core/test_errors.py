import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.core.errors import AppError, install_error_handlers

pytestmark = pytest.mark.unit


class Body(BaseModel):
    email: str
    count: int


def _app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise AppError("otp_invalid", "Wrong code", 400, {"attempts_left": 2})

    @app.post("/body")
    async def body(b: Body) -> Body:
        return b

    return app


async def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=_app()), base_url="http://t")


async def test_app_error_maps_to_error_envelope() -> None:
    async with await _client() as c:
        r = await c.get("/boom")
    assert r.status_code == 400
    assert r.json() == {
        "error": {"code": "otp_invalid", "message": "Wrong code", "details": {"attempts_left": 2}}
    }


async def test_validation_error_maps_to_422_envelope_with_fields() -> None:
    async with await _client() as c:
        r = await c.post("/body", json={"email": "a@b.c", "count": "many"})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert any(f["loc"][-1] == "count" for f in err["details"]["fields"])


async def test_unknown_route_uses_envelope() -> None:
    async with await _client() as c:
        r = await c.get("/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
