from datetime import UTC, datetime

import httpx
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db


def row(uid: ObjectId | None, graph: str | None, model: str, cost: float, at: datetime) -> dict:
    return {
        "user_id": uid,
        "graph": graph,
        "node": "n",
        "model": model,
        "input_tokens": 1000,
        "output_tokens": 200,
        "cache_read_tokens": 0,
        "cost_usd": cost,
        "latency_ms": 10,
        "created_at": at,
        "updated_at": at,
    }


async def test_month_usage_by_graph_and_model(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    uid = ObjectId(ravi)
    now = clock.now()
    # Ravi is in Asia/Kolkata: December starts at 2026-11-30 18:30 UTC.
    in_month = datetime(2026, 11, 30, 19, 0, tzinfo=UTC)
    last_month = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
    await db["llm_usage"].insert_many(
        [
            row(uid, "matching", "claude-haiku", 0.01, now),
            row(uid, "matching", "claude-haiku", 0.02, in_month),
            row(uid, "matching", "claude-sonnet", 0.10, now),
            row(uid, "tailoring", "claude-sonnet", 0.30, now),
            row(uid, None, "voyage", 0.001, now),
            row(uid, "tailoring", "claude-sonnet", 9.0, last_month),
            row(None, "job_ingestion", "claude-haiku", 5.0, now),
        ]
    )

    body = (await app_client.get("/api/v1/usage", params={"range": "month"})).json()
    assert body["range"] == "month"
    assert body["since"].startswith("2026-12-01T00:00:00")
    assert body["calls"] == 5
    assert body["input_tokens"] == 5000 and body["output_tokens"] == 1000
    assert round(body["cost_usd"], 6) == 0.431

    graphs = {g["graph"]: g for g in body["by_graph"]}
    assert [g["graph"] for g in body["by_graph"]] == ["tailoring", "matching", "other"]
    assert graphs["tailoring"]["cost_usd"] == 0.3 and graphs["tailoring"]["calls"] == 1
    matching = graphs["matching"]
    assert matching["calls"] == 3 and round(matching["cost_usd"], 6) == 0.13
    assert {m["model"]: (m["calls"], round(m["cost_usd"], 6)) for m in matching["models"]} == {
        "claude-sonnet": (1, 0.1),
        "claude-haiku": (2, 0.03),
    }

    # Another user's usage is theirs alone.
    other = (await other_client.get("/api/v1/usage")).json()
    assert other["calls"] == 0 and other["by_graph"] == [] and other["cost_usd"] == 0


async def test_usage_rejects_unknown_range_and_requires_sign_in(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    assert (await app_client.get("/api/v1/usage", params={"range": "year"})).status_code == 422
    app_client.cookies.clear()
    assert (await app_client.get("/api/v1/usage")).status_code == 401


async def test_cli_report_covers_all_users(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    from datetime import timedelta

    from app.cli.usage import build_report

    uid = ObjectId(ravi)
    now = clock.now()
    gone = ObjectId()
    await db["llm_usage"].insert_many(
        [
            row(uid, "matching", "claude-haiku", 0.25, now),
            row(uid, "tailoring", "claude-sonnet", 1.0, now - timedelta(days=3)),
            row(uid, "tailoring", "claude-sonnet", 50.0, now - timedelta(days=40)),
            row(None, "job_ingestion", "claude-haiku", 2.0, now),
            row(gone, "matching", "claude-haiku", 0.5, now),
        ]
    )
    text = await build_report(db, clock, 30)
    lines = text.splitlines()
    assert lines[0] == "LLM usage, last 30 days"
    assert lines[2].startswith("(shared: ingestion etc.)") and lines[2].endswith("$2.00")
    ravi_line = next(line for line in lines if "ravi" in line)
    assert ravi_line.split()[1] == "2" and ravi_line.endswith("$1.25")
    assert any(line.startswith(f"deleted:{gone}") for line in lines)
    assert lines[-1].startswith("total") and lines[-1].endswith("$3.75")
