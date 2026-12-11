"""`python -m app.cli usage report --days 30`: LLM cost across all users (operator view, S62)."""

import asyncio
from datetime import datetime, timedelta
from typing import Any, cast

import typer
from bson import ObjectId

from app.config import get_settings
from app.core.clock import Clock, SystemClock
from app.db.client import Db, create_client, database
from app.db.repositories.llm_usage import LlmUsageRepository

usage_cli = typer.Typer(no_args_is_help=True, help="LLM usage and cost")


def format_report(rows: list[dict[str, Any]], emails: dict[ObjectId, str], days: int) -> str:
    """Plain-text table, most expensive user first, with a total line."""
    lines = [
        f"LLM usage, last {days} days",
        f"{'user':<36} {'calls':>7} {'tokens in/out':>21} {'cost':>10}",
    ]
    for r in rows:
        uid = r["_id"]
        who = "(shared: ingestion etc.)" if uid is None else emails.get(uid, f"deleted:{uid}")
        tokens = f"{r['input_tokens']:,}/{r['output_tokens']:,}"
        lines.append(
            f"{who:<36} {r['calls']:>7} {tokens:>21} {'$' + format(r['cost_usd'], '.2f'):>10}"
        )
    total = sum(r["cost_usd"] for r in rows)
    calls = sum(r["calls"] for r in rows)
    lines.append(f"{'total':<36} {calls:>7} {'':>21} {'$' + format(total, '.2f'):>10}")
    return "\n".join(lines)


async def build_report(db: Db, clock: Clock, days: int) -> str:
    since: datetime = clock.now() - timedelta(days=days)
    rows = await LlmUsageRepository(db, clock).report_by_user(since)
    ids = [r["_id"] for r in rows if r["_id"] is not None]
    emails: dict[ObjectId, str] = {}
    async for u in db["users"].find({"_id": {"$in": ids}}, {"email": 1}):
        emails[cast(ObjectId, u["_id"])] = str(u["email"])
    return format_report(rows, emails, days)


@usage_cli.command("report")
def report(days: int = typer.Option(30, "--days", min=1, max=366)) -> None:
    """Cost and tokens per user over the last N days."""

    async def go() -> None:
        settings = get_settings()
        client = create_client(settings)
        try:
            typer.echo(
                await build_report(database(client, settings.mongodb_db), SystemClock(), days)
            )
        finally:
            await client.close()

    asyncio.run(go())
