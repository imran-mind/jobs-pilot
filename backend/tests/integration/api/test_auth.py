import re

import httpx
import pytest

from app.core.clock import FixedClock
from app.email.base import FakeEmailSender

pytestmark = pytest.mark.integration

RAVI = "ravi.menon@example.com"


def last_code(fake: FakeEmailSender) -> str:
    match = re.search(r"\b(\d{6})\b", fake.sent[-1].text)
    assert match
    return match.group(1)


async def request(
    client: httpx.AsyncClient, email: str = RAVI, ip: str = "10.0.0.1"
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/otp/request", json={"email": email}, headers={"X-Forwarded-For": ip}
    )


async def verify(client: httpx.AsyncClient, code: str, email: str = RAVI) -> httpx.Response:
    return await client.post("/api/v1/auth/otp/verify", json={"email": email, "code": code})


async def test_full_sign_in_flow(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender
) -> None:
    r = await request(app_client, "  Ravi.Menon@Example.com ")
    assert r.status_code == 204
    sent = fake_email.sent[-1]
    code = last_code(fake_email)
    assert sent.to == RAVI
    assert sent.subject == f"Your JobPilot code: {code}"
    assert "expires in 10 minutes" in sent.text

    r = await verify(app_client, code)
    assert r.status_code == 200
    assert r.json() == {"next": "/onboarding/upload"}
    cookie = r.headers["set-cookie"]
    assert "jp_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie

    me = await app_client.get("/api/v1/me")
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == RAVI and body["onboarding_step"] == "upload"
    assert body["agent"]["status"] == "draft"


async def test_wrong_code_counts_down_then_expires_even_with_right_code(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender
) -> None:
    await request(app_client)
    code = last_code(fake_email)
    wrong = "000000" if code != "000000" else "111111"
    lefts = []
    for _ in range(4):
        r = await verify(app_client, wrong)
        assert r.json()["error"]["code"] == "otp_invalid"
        lefts.append(r.json()["error"]["details"]["attempts_left"])
    assert lefts == [4, 3, 2, 1]
    r = await verify(app_client, wrong)
    assert r.json()["error"]["code"] == "otp_expired"
    r = await verify(app_client, code)
    assert r.status_code == 400 and r.json()["error"]["code"] == "otp_expired"


async def test_expired_code_is_rejected(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender, clock: FixedClock
) -> None:
    await request(app_client)
    code = last_code(fake_email)
    clock.advance(minutes=11)
    r = await verify(app_client, code)
    assert r.json()["error"]["code"] == "otp_expired"


async def test_used_code_cannot_be_reused(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender
) -> None:
    await request(app_client)
    code = last_code(fake_email)
    assert (await verify(app_client, code)).status_code == 200
    r = await verify(app_client, code)
    assert r.json()["error"]["code"] == "otp_expired"


async def test_new_request_invalidates_old_code(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender, clock: FixedClock
) -> None:
    await request(app_client)
    first = last_code(fake_email)
    clock.advance(seconds=61)
    await request(app_client)
    second = last_code(fake_email)
    if first != second:
        r = await verify(app_client, first)
        assert r.status_code == 400
    assert (await verify(app_client, second)).status_code == 200


async def test_non_allowlisted_email_gets_204_and_no_email(
    app_client: httpx.AsyncClient, fake_email: FakeEmailSender
) -> None:
    r = await request(app_client, "stranger@example.com")
    assert r.status_code == 204
    assert fake_email.sent == []


async def test_cooldown_returns_429_with_retry_after(
    app_client: httpx.AsyncClient, clock: FixedClock
) -> None:
    assert (await request(app_client)).status_code == 204
    clock.advance(seconds=20)
    r = await request(app_client)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "otp_cooldown"
    assert r.json()["error"]["details"]["retry_after"] == 40
    clock.advance(seconds=41)
    assert (await request(app_client)).status_code == 204


async def test_per_ip_rate_limit(app_client: httpx.AsyncClient, clock: FixedClock) -> None:
    statuses = []
    for i in range(31):
        clock.advance(seconds=1)
        statuses.append(
            (await request(app_client, f"user{i}@example.com", ip="10.9.9.9")).status_code
        )
    assert statuses[:30] == [204] * 30
    assert statuses[30] == 429


async def test_me_requires_session(app_client: httpx.AsyncClient) -> None:
    r = await app_client.get("/api/v1/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


async def test_sign_out_invalidates_session(app_client: httpx.AsyncClient, ravi: str) -> None:
    assert (await app_client.get("/api/v1/me")).status_code == 200
    token = app_client.cookies.get("jp_session")
    r = await app_client.post("/api/v1/auth/sign-out")
    assert r.status_code == 204
    app_client.cookies.set("jp_session", token or "")
    assert (await app_client.get("/api/v1/me")).status_code == 401


async def test_mutating_request_with_foreign_origin_is_rejected(
    app_client: httpx.AsyncClient,
) -> None:
    r = await app_client.post(
        "/api/v1/auth/otp/request", json={"email": RAVI}, headers={"Origin": "https://evil.example"}
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "bad_origin"


async def test_invalid_email_is_validation_error(app_client: httpx.AsyncClient) -> None:
    r = await request(app_client, "not-an-email")
    assert r.status_code == 422


async def test_patch_me_updates_name_and_timezone(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await app_client.patch(
        "/api/v1/me", json={"name": "Ravi Menon", "timezone": "Europe/Berlin"}
    )
    assert r.status_code == 200
    assert r.json()["name"] == "Ravi Menon" and r.json()["timezone"] == "Europe/Berlin"
    bad = await app_client.patch("/api/v1/me", json={"timezone": "Mars/Base"})
    assert bad.status_code == 422
