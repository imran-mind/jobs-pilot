import httpx
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.digests import DigestRepository
from app.models.digest import Digest
from tests.integration.api.test_matches import seed


async def test_history_list_and_detail(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    uid = ObjectId(ravi)
    ids = await seed(db, clock, uid, [91, 78])
    repo = DigestRepository(db, clock)
    empty, _ = await repo.claim(
        Digest(user_id=uid, digest_date="2026-12-10", status="skipped_empty", jobs_checked=380)
    )
    sent, _ = await repo.claim(
        Digest(
            user_id=uid,
            digest_date="2026-12-11",
            status="sent",
            sent_at=clock.now(),
            match_ids=ids,
            jobs_checked=412,
            threshold=75,
        )
    )

    body = (await app_client.get("/api/v1/digests")).json()
    assert [d["digest_date"] for d in body["items"]] == ["2026-12-11", "2026-12-10"]
    assert body["items"][0] | {"sent_at": None} == {
        "id": sent.id_str,
        "digest_date": "2026-12-11",
        "status": "sent",
        "sent_at": None,
        "match_count": 2,
        "jobs_checked": 412,
        "threshold": 75,
    }
    assert body["items"][1]["status"] == "skipped_empty" and body["items"][1]["match_count"] == 0

    detail = (await app_client.get(f"/api/v1/digests/{sent.id_str}")).json()
    assert [c["score"] for c in detail["matches"]] == [91, 78]
    assert detail["matches"][0]["job"]["company"] == "Northwind Pay"

    # Other users see nothing, and can't open it.
    assert (await other_client.get("/api/v1/digests")).json()["items"] == []
    assert (await other_client.get(f"/api/v1/digests/{sent.id_str}")).status_code == 404
    assert (await app_client.get("/api/v1/digests/nope")).status_code == 404
    assert (await app_client.get(f"/api/v1/digests/{empty.id_str}")).json()["matches"] == []


async def test_requires_sign_in(app_client: httpx.AsyncClient) -> None:
    assert (await app_client.get("/api/v1/digests")).status_code == 401
