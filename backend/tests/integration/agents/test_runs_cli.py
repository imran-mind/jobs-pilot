from datetime import timedelta

from bson import ObjectId

from app.cli.runs import describe_run
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.agent_runs import AgentRunRepository
from app.models.agent_run import AgentRun


async def test_runs_show_prints_steps_stats_errors_and_usage(db: Db, clock: FixedClock) -> None:
    uid = ObjectId()
    run = await AgentRunRepository(db, clock).create(
        AgentRun(
            user_id=uid,
            graph="digest",
            status="failed",
            step="send",
            error="smtp refused ravi.menon@example.com",
            stats={"jobs_checked": 412, "sent": 0},
        )
    )
    now = clock.now()
    base = {"user_id": uid, "run_id": run.oid, "graph": "digest", "cache_read_tokens": 0}
    await db["llm_usage"].insert_many(
        [
            base
            | {
                "node": "score",
                "model": "claude-haiku",
                "input_tokens": 900,
                "output_tokens": 80,
                "cost_usd": 0.002,
                "latency_ms": 640,
                "created_at": now + timedelta(seconds=2),
            },
            base
            | {
                "node": "analyze",
                "model": "claude-sonnet",
                "input_tokens": 3000,
                "output_tokens": 400,
                "cost_usd": 0.015,
                "latency_ms": 2100,
                "created_at": now + timedelta(seconds=1),
            },
            base
            | {
                "run_id": ObjectId(),
                "node": "other_run",
                "model": "x",
                "input_tokens": 1,
                "output_tokens": 1,
                "cost_usd": 9.0,
                "latency_ms": 1,
                "created_at": now,
            },
        ]
    )

    text = await describe_run(db, clock, run.id_str)
    assert text is not None
    lines = text.splitlines()
    assert lines[0] == f"run {run.id_str}  graph=digest  status=failed"
    assert "last step=send" in lines[2]
    assert "error: smtp refused [email]" in lines
    assert "  jobs_checked: 412" in lines and "  sent: 0" in lines
    calls = [line for line in lines if line.startswith("  20")]
    assert [c.split()[1] for c in calls] == ["analyze", "score"]  # in time order
    assert "other_run" not in text
    assert lines[-1] == "llm cost: $0.0170"


async def test_runs_show_unknown_or_bad_id(db: Db, clock: FixedClock) -> None:
    assert await describe_run(db, clock, str(ObjectId())) is None
    assert await describe_run(db, clock, "not-an-id") is None
