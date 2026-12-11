"""score_job graph: analyze → embed → score (docs/agents.md §5, paste-a-job)."""

from functools import partial
from typing import Any

from bson import ObjectId
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.agents.score_job import nodes
from app.agents.score_job.state import ScoreJobState
from app.models.agent_run import AgentRun


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(ScoreJobState)
    g.add_node("analyze", partial(nodes.analyze, deps=deps))
    g.add_node("embed", partial(nodes.embed, deps=deps))
    g.add_node("score", partial(nodes.score, deps=deps))
    g.add_edge(START, "analyze")
    g.add_edge("analyze", "embed")
    g.add_edge("embed", "score")
    g.add_edge("score", END)
    return g.compile(checkpointer=checkpointer)


async def start_score_job(
    runner: AgentRunner, user_id: ObjectId, job_id: ObjectId, *, wait: bool = False
) -> AgentRun:
    return await runner.start_run(
        "score_job",
        {"user_id": str(user_id), "job_id": str(job_id)},
        user_id,
        input_ref={"job_id": str(job_id)},
        wait=wait,
    )
