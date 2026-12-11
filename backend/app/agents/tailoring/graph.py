"""Tailoring graph wiring (docs/agents.md §6). Logic lives in nodes.py and app/services."""

from functools import partial
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.tailoring import nodes
from app.agents.tailoring.state import TailoringState


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(TailoringState)
    g.add_node("load_inputs", partial(nodes.load_inputs, deps=deps))
    g.add_node("select_evidence", partial(nodes.select_evidence, deps=deps))
    g.add_node("rewrite", partial(nodes.rewrite, deps=deps))
    g.add_node("verify_grounding", partial(nodes.verify_grounding, deps=deps))
    g.add_node("fallback_untailored", nodes.fallback_untailored)
    g.add_node("render_files", partial(nodes.render_files, deps=deps))
    g.add_node("compute_diff", nodes.compute_diff)
    g.add_node("save", partial(nodes.save, deps=deps))

    g.add_edge(START, "load_inputs")
    g.add_edge("load_inputs", "select_evidence")
    g.add_edge("select_evidence", "rewrite")
    g.add_edge("rewrite", "verify_grounding")
    g.add_conditional_edges(
        "verify_grounding",
        partial(nodes.route_after_verify, deps=deps),
        {
            "render_files": "render_files",
            "rewrite": "rewrite",
            "fallback_untailored": "fallback_untailored",
        },
    )
    g.add_edge("fallback_untailored", "render_files")
    g.add_edge("render_files", "compute_diff")
    g.add_edge("compute_diff", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer)
