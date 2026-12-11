import json

import httpx
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from tests.integration.api.test_matches import seed


async def test_export_downloads_json(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    await seed(db, clock, ObjectId(ravi), [88])
    r = await app_client.get("/api/v1/me/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert (
        r.headers["content-disposition"] == 'attachment; filename="jobpilot-export-2026-12-11.json"'
    )
    data = json.loads(r.text)
    assert data["user"]["email"] == "ravi.menon@example.com"
    assert data["matches"][0]["score"] == 88 and data["matches"][0]["job"]["company"]


async def test_delete_signs_out_and_removes_the_user(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    await seed(db, clock, ObjectId(ravi), [88])
    r = await app_client.delete("/api/v1/me")
    assert r.status_code == 204
    assert 'jp_session=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]
    assert (await app_client.get("/api/v1/me")).status_code == 401
    assert await db["users"].count_documents({"_id": ObjectId(ravi)}) == 0
    assert await db["matches"].count_documents({"user_id": ObjectId(ravi)}) == 0
    assert await db["sessions"].count_documents({"user_id": ObjectId(ravi)}) == 0
    assert (await other_client.get("/api/v1/me")).status_code == 200


async def test_requires_sign_in(app_client: httpx.AsyncClient) -> None:
    assert (await app_client.get("/api/v1/me/export")).status_code == 401
    assert (await app_client.delete("/api/v1/me")).status_code == 401
