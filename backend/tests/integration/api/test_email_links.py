from datetime import timedelta

import httpx
import pytest
from bson import ObjectId

from app.auth.signing import LinkSigner
from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.users import UserRepository
from tests.integration.api.test_matches import seed

pytestmark = pytest.mark.integration


def signer(app_client: httpx.AsyncClient, clock: FixedClock) -> LinkSigner:
    settings: Settings = app_client.app.state.settings  # type: ignore[attr-defined]
    return LinkSigner(settings, clock)


async def test_feedback_link_records_once_and_redirects(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    (mid,) = await seed(db, clock, uid, [91])
    token = signer(app_client, clock).sign(uid, "good_fit", mid)
    anon = httpx.AsyncClient(transport=app_client._transport, base_url="http://testserver")
    async with anon:
        for _ in range(2):  # reused token is idempotent
            r = await anon.get("/api/v1/feedback/email", params={"token": token})
            assert r.status_code == 303
            assert r.headers["location"].startswith(
                "http://localhost:3000/feedback/thanks?kind=good_fit"
            )
    rows = await FeedbackRepository(db).for_match(uid, mid)
    assert [(f.kind, f.channel) for f in rows] == [("good_fit", "email")]


async def test_not_for_me_reason_from_thanks_page(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    (mid,) = await seed(db, clock, uid, [91])
    s = signer(app_client, clock)
    token = s.sign(uid, "not_for_me", mid)
    await app_client.get("/api/v1/feedback/email", params={"token": token})
    r = await app_client.post(
        "/api/v1/feedback/email/reason", json={"token": token, "reason": "too_junior"}
    )
    assert r.status_code == 204
    rows = await FeedbackRepository(db).for_match(uid, mid)
    assert [(f.kind, f.reason) for f in rows] == [("not_for_me", "too_junior")]
    good = s.sign(uid, "good_fit", mid)
    r = await app_client.post(
        "/api/v1/feedback/email/reason", json={"token": good, "reason": "other"}
    )
    assert r.status_code == 400


async def test_expired_and_tampered_links(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    (mid,) = await seed(db, clock, uid, [91])
    s = signer(app_client, clock)
    old = s.sign(uid, "applied", mid)
    tampered = s.sign(uid, "good_fit", mid)[:-3] + "abc"
    clock.advance(days=15)
    r = await app_client.get("/api/v1/feedback/email", params={"token": old})
    assert r.status_code == 303 and r.headers["location"].endswith("kind=expired")
    r = await app_client.get("/api/v1/feedback/email", params={"token": tampered})
    assert r.headers["location"].endswith("kind=invalid")
    # A fresh token for one action can't be replayed as another.
    unsub = s.sign(uid, "unsubscribe")
    r = await app_client.get("/api/v1/feedback/email", params={"token": unsub})
    assert r.headers["location"].endswith("kind=invalid")
    assert await FeedbackRepository(db).for_match(uid, mid) == []


async def test_unsubscribe_and_pause_week(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    users = UserRepository(db, clock)
    await users.set_fields(uid, {"agent.status": "active"})
    s = signer(app_client, clock)
    anon = httpx.AsyncClient(transport=app_client._transport, base_url="http://testserver")
    async with anon:
        r = await anon.get("/api/v1/email/unsubscribe", params={"token": s.sign(uid, "pause_week")})
        assert r.headers["location"].endswith("kind=paused")
        user = await users.get(uid)
        assert user is not None and user.agent.status == "paused"
        assert user.agent.paused_until == clock.now() + timedelta(days=7)

        await users.set_fields(uid, {"agent.status": "active", "agent.paused_until": None})
        # RFC 8058 one-click: POST from the mail provider, no Origin header.
        r = await anon.post(
            "/api/v1/email/unsubscribe", params={"token": s.sign(uid, "unsubscribe")}
        )
        assert r.status_code == 200 and r.json() == {"status": "unsubscribed"}
        user = await users.get(uid)
        assert (
            user is not None and user.agent.status == "paused" and user.agent.paused_until is None
        )
        assert user.agent.next_run_at is None
