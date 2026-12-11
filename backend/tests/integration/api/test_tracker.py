import httpx
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from tests.integration.api.test_matches import seed


def column(board: dict, cid: str) -> list[str]:
    return [c["id"] for c in next(col for col in board["columns"] if col["id"] == cid)["items"]]


async def test_board_moves_applied_from_feedback_and_nudge(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    a, b, c, d = (str(x) for x in await seed(db, clock, ObjectId(ravi), [91, 85, 80, 70]))
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    assert [col["id"] for col in board["columns"]] == [
        "recommended",
        "saved",
        "applied",
        "interviewing",
        "offer",
        "rejected",
    ]
    assert [col["move_to"] for col in board["columns"]][:2] == ["new", "saved"]
    assert sorted(column(board, "recommended")) == sorted([a, b, c, d])
    assert board["nudges"] == 0

    # Move cards like the board does.
    assert (await app_client.post(f"/api/v1/matches/{a}/status", json={"status": "saved"})).json()[
        "status"
    ] == "saved"
    await app_client.post(f"/api/v1/matches/{d}/status", json={"status": "dismissed"})
    # 'Applied' from the email/app feedback moves the card automatically.
    r = await app_client.post("/api/v1/feedback", json={"match_id": b, "kind": "applied"})
    assert r.status_code == 201
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    assert column(board, "saved") == [a]
    assert column(board, "applied") == [b]
    assert d not in str(board)  # dismissed jobs are off the board
    applied_card = next(col for col in board["columns"] if col["id"] == "applied")["items"][0]
    assert applied_card["applied_at"] is not None and applied_card["nudge"] is None

    # Seven days later: a follow-up nudge.
    clock.advance(days=7)
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    card = next(col for col in board["columns"] if col["id"] == "applied")["items"][0]
    assert board["nudges"] == 1
    assert card["nudge"] == "You applied to Northwind Pay 7 days ago. Consider a short follow-up."

    # Moving on to interviewing keeps applied_at and clears the nudge; back to applied keeps
    # the original date.
    await app_client.post(f"/api/v1/matches/{b}/status", json={"status": "interviewing"})
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    assert column(board, "interviewing") == [b] and board["nudges"] == 0
    await app_client.post(f"/api/v1/matches/{b}/status", json={"status": "applied"})
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    assert board["nudges"] == 1

    # Dismiss the nudge.
    r = await app_client.post(f"/api/v1/matches/{b}/nudge/dismiss")
    assert r.status_code == 204
    assert (await app_client.get("/api/v1/matches/tracker")).json()["nudges"] == 0

    # Offer and rejected columns; back to recommended.
    await app_client.post(f"/api/v1/matches/{c}/status", json={"status": "offer"})
    await app_client.post(f"/api/v1/matches/{a}/status", json={"status": "rejected"})
    board = (await app_client.get("/api/v1/matches/tracker")).json()
    assert column(board, "offer") == [c] and column(board, "rejected") == [a]
    await app_client.post(f"/api/v1/matches/{a}/status", json={"status": "new"})
    assert a in column((await app_client.get("/api/v1/matches/tracker")).json(), "recommended")

    # Stats still count the application after it moved on.
    stats = (await app_client.get("/api/v1/matches/stats")).json()
    assert stats["applied"] == 1

    # Isolation.
    other = (await other_client.get("/api/v1/matches/tracker")).json()
    assert all(col["items"] == [] for col in other["columns"])
    assert (await other_client.post(f"/api/v1/matches/{b}/nudge/dismiss")).status_code == 404


async def test_tracker_validation_and_auth(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await app_client.post(f"/api/v1/matches/{ObjectId()}/status", json={"status": "hired"})
    assert r.status_code == 422
    app_client.cookies.clear()
    assert (await app_client.get("/api/v1/matches/tracker")).status_code == 401
