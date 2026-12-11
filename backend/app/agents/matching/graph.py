"""Matching graph wiring (docs/agents.md §5). Logic lives in nodes.py and app/services."""

import itertools
from functools import partial
from typing import Any, cast

from bson import ObjectId
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.matching import nodes
from app.agents.matching.state import MatchingState


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(MatchingState)
    g.add_node("load_context", partial(nodes.load_context, deps=deps))
    g.add_node("retrieve_candidates", partial(nodes.retrieve_candidates, deps=deps))
    g.add_node("apply_hard_filters", nodes.apply_hard_filters)
    g.add_node("score_deterministic", partial(nodes.score_deterministic, deps=deps))
    g.add_node("shortlist", partial(nodes.shortlist, deps=deps))
    g.add_node("llm_assess", partial(nodes.llm_assess, deps=deps))
    g.add_node("finalize_scores", partial(nodes.finalize_scores, deps=deps))
    g.add_node("rank_and_cap", nodes.rank_and_cap_node)
    g.add_node("persist_matches", partial(nodes.persist_matches, deps=deps))
    order = [
        "load_context",
        "retrieve_candidates",
        "apply_hard_filters",
        "score_deterministic",
        "shortlist",
        "llm_assess",
        "finalize_scores",
        "rank_and_cap",
        "persist_matches",
    ]
    g.add_edge(START, order[0])
    for a, b in itertools.pairwise(order):
        g.add_edge(a, b)
    g.add_edge(order[-1], END)
    return g.compile(checkpointer=checkpointer)


async def run_matching(
    deps: Deps,
    user_id: ObjectId,
    job_ids: list[ObjectId] | None = None,
    *,
    run_id: str | None = None,
    paste: bool = True,
) -> MatchingState:
    """Standalone entry (digest subgraph, paste-a-job). No checkpointer: not interactive."""
    graph = build_graph(deps)
    state: MatchingState = {
        "user_id": str(user_id),
        "job_ids": [str(j) for j in job_ids] if job_ids else None,
    }
    if job_ids and not paste:
        state["paste"] = False
    result = await graph.ainvoke(
        state,
        config={
            "metadata": {"user_id": str(user_id), "run_id": run_id, "graph": "matching"},
            "callbacks": deps.callbacks,
        },
    )
    return cast(MatchingState, result)
