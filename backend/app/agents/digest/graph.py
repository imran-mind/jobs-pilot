"""Digest graph wiring (docs/agents.md §7). Logic lives in nodes.py and app/services."""

from datetime import date
from functools import partial
from typing import Any

from bson import ObjectId
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.digest import nodes
from app.agents.digest.state import DigestState
from app.agents.runner import AgentRunner
from app.models.agent_run import AgentRun


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(DigestState)
    g.add_node("guard_idempotency", partial(nodes.guard_idempotency, deps=deps))
    g.add_node("run_matching", partial(nodes.run_matching, deps=deps))
    g.add_node("check_empty_streak", partial(nodes.check_empty_streak, deps=deps))
    g.add_node("plan_tailoring", partial(nodes.plan_tailoring, deps=deps))
    g.add_node("tailor_one", partial(nodes.tailor_one, deps=deps))
    g.add_node("compose_email", partial(nodes.compose_email, deps=deps))
    g.add_node("send_email", partial(nodes.send_email, deps=deps))
    g.add_node("mark_sent", partial(nodes.mark_sent, deps=deps))
    g.add_node("finish", nodes.finish)

    g.add_edge(START, "guard_idempotency")
    g.add_conditional_edges(
        "guard_idempotency", nodes.after_guard, {"finish": "finish", "run_matching": "run_matching"}
    )
    g.add_edge("run_matching", "check_empty_streak")
    g.add_edge("check_empty_streak", "plan_tailoring")
    g.add_conditional_edges(
        "plan_tailoring", nodes.after_streak, ["tailor_one", "compose_email", "finish"]
    )
    g.add_edge("tailor_one", "compose_email")
    g.add_edge("compose_email", "send_email")
    g.add_edge("send_email", "mark_sent")
    g.add_edge("mark_sent", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


async def start_digest(
    runner: AgentRunner, user_id: ObjectId, digest_date: date | str, *, wait: bool = False
) -> AgentRun:
    """The one entrypoint: run-now, the CLI and the scheduled worker job all call this."""
    day = digest_date if isinstance(digest_date, str) else digest_date.isoformat()
    return await runner.start_run(
        "digest",
        {"user_id": str(user_id), "digest_date": day},
        user_id,
        input_ref={"digest_date": day},
        wait=wait,
    )
