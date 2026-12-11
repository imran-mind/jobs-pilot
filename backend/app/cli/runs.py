"""`python -m app.cli runs show <run_id>`: why did a run do what it did (S63)."""

import asyncio
import json
from typing import Any

import typer
from bson import ObjectId
from bson.errors import InvalidId

from app.config import get_settings
from app.core.clock import Clock, SystemClock
from app.core.redact import redact_value
from app.db.client import Db, create_client, database
from app.db.repositories.agent_runs import AgentRunRepository

runs_cli = typer.Typer(no_args_is_help=True, help="Inspect agent runs")


def _when(value: Any) -> str:
    return value.isoformat() if value is not None else "-"


async def describe_run(db: Db, clock: Clock, run_id: str) -> str | None:
    """Plain-text report: header, stats, error, then each LLM call in order (the run's steps)."""
    try:
        oid = ObjectId(run_id)
    except (InvalidId, TypeError):
        return None
    run = await AgentRunRepository(db, clock).get(oid)
    if run is None:
        return None
    lines = [
        f"run {run.id_str}  graph={run.graph}  status={run.status}",
        f"user_id={run.user_id or '-'}  thread_id={run.thread_id}",
        f"started={_when(run.started_at)}  finished={_when(run.finished_at)}"
        f"  last step={run.step or '-'}",
    ]
    if run.error:
        lines.append(f"error: {redact_value(run.error)}")
    if run.needs_input:
        lines.append(f"needs input: {json.dumps(redact_value(run.needs_input), default=str)}")
    lines.append("stats:")
    for key, value in sorted(run.stats.items()):
        lines.append(f"  {key}: {json.dumps(redact_value(value), default=str)}")

    calls: list[dict[str, Any]] = (
        await db["llm_usage"].find({"run_id": oid}).sort("created_at", 1).to_list()
    )
    lines.append(f"llm calls ({len(calls)}):")
    total = 0.0
    for c in calls:
        total += float(c.get("cost_usd") or 0.0)
        lines.append(
            f"  {_when(c.get('created_at'))}  {c.get('node') or '-':<22} {c.get('model'):<28}"
            f" in={c.get('input_tokens', 0)} out={c.get('output_tokens', 0)}"
            f" {c.get('latency_ms', 0)}ms ${c.get('cost_usd', 0.0):.4f}"
        )
    lines.append(f"llm cost: ${total:.4f}")
    return "\n".join(lines)


@runs_cli.command("show")
def show(run_id: str) -> None:
    """Print a run's status, steps (LLM calls by node), stats, errors and usage."""

    async def go() -> str | None:
        settings = get_settings()
        client = create_client(settings)
        try:
            return await describe_run(database(client, settings.mongodb_db), SystemClock(), run_id)
        finally:
            await client.close()

    text = asyncio.run(go())
    if text is None:
        typer.echo(f"no run {run_id}")
        raise typer.Exit(1)
    typer.echo(text)
