"""LLM usage visibility (S62): what the agent's AI calls cost this user."""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId

from app.db.repositories.llm_usage import LlmUsageRepository
from app.schemas.usage import UsageGraphRow, UsageModelRow, UsageOut, UsageRange


def month_start(now: datetime, timezone: str) -> datetime:
    """Start of the user's current calendar month, as an aware datetime."""
    local = now.astimezone(ZoneInfo(timezone))
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def build_usage(range_: UsageRange, since: datetime, rows: list[dict[str, Any]]) -> UsageOut:
    graphs: dict[str, UsageGraphRow] = {}
    for r in rows:
        graph = r["_id"]["graph"]
        g = graphs.setdefault(graph, UsageGraphRow(graph=graph))
        m = UsageModelRow(
            model=r["_id"]["model"],
            calls=r["calls"],
            input_tokens=r["input_tokens"],
            output_tokens=r["output_tokens"],
            cost_usd=r["cost_usd"],
        )
        g.models.append(m)
        g.calls += m.calls
        g.input_tokens += m.input_tokens
        g.output_tokens += m.output_tokens
        g.cost_usd += m.cost_usd
    by_graph = sorted(graphs.values(), key=lambda g: (-g.cost_usd, g.graph))
    for g in by_graph:
        g.cost_usd = round(g.cost_usd, 6)
    return UsageOut(
        range=range_,
        since=since,
        calls=sum(g.calls for g in by_graph),
        input_tokens=sum(g.input_tokens for g in by_graph),
        output_tokens=sum(g.output_tokens for g in by_graph),
        cost_usd=round(sum(g.cost_usd for g in by_graph), 6),
        by_graph=by_graph,
    )


async def usage_for(
    repo: LlmUsageRepository, user_id: ObjectId, timezone: str, now: datetime, range_: UsageRange
) -> UsageOut:
    since = month_start(now, timezone)
    rows = await repo.by_graph_and_model(user_id, since)
    return build_usage(range_, since, rows)
