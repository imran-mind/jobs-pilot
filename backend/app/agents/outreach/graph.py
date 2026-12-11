"""Outreach drafts graph wiring (S68). Logic lives in nodes.py and app/services/outreach.py."""

from functools import partial
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.outreach import nodes
from app.agents.outreach.state import OutreachState
from app.agents.tailoring import nodes as tailoring_nodes


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(OutreachState)
    g.add_node("load_inputs", partial(nodes.load_inputs, deps=deps))
    g.add_node("select_evidence", partial(tailoring_nodes.select_evidence, deps=deps))
    g.add_node("draft", partial(nodes.draft, deps=deps))
    g.add_node("verify", partial(nodes.verify, deps=deps))
    g.add_node("save", partial(nodes.save, deps=deps))
    g.add_node("give_up", partial(nodes.give_up, deps=deps))
    g.add_edge(START, "load_inputs")
    g.add_edge("load_inputs", "select_evidence")
    g.add_edge("select_evidence", "draft")
    g.add_edge("draft", "verify")
    g.add_conditional_edges(
        "verify",
        partial(nodes.route_after_verify, deps=deps),
        {"save": "save", "draft": "draft", "give_up": "give_up"},
    )
    g.add_edge("save", END)
    g.add_edge("give_up", END)
    return g.compile(checkpointer=checkpointer)
