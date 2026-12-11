"""Profile ingestion graph wiring (logic lives in nodes.py)."""

from functools import partial
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.profile_ingestion import nodes
from app.agents.profile_ingestion.state import ProfileIngestionState


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(ProfileIngestionState)
    g.add_node("extract_text", partial(nodes.extract_text, deps=deps))
    g.add_node("extract_structured_resume", partial(nodes.extract_structured_resume, deps=deps))
    g.add_node("extract_structured_linkedin", partial(nodes.extract_structured_linkedin, deps=deps))
    g.add_node("merge_sources", partial(nodes.merge_sources, deps=deps))
    g.add_node("compute_skill_evidence", partial(nodes.compute_skill_evidence, deps=deps))
    g.add_node("detect_conflicts", partial(nodes.detect_conflicts, deps=deps))
    g.add_node("await_user", nodes.await_user)
    g.add_node("apply_resolutions", nodes.apply_resolutions)
    g.add_node("embed_profile", partial(nodes.embed_profile, deps=deps))
    g.add_node("save_version", partial(nodes.save_version, deps=deps))

    g.add_edge(START, "extract_text")
    g.add_edge("extract_text", "extract_structured_resume")
    g.add_edge("extract_text", "extract_structured_linkedin")
    g.add_edge(["extract_structured_resume", "extract_structured_linkedin"], "merge_sources")
    g.add_edge("merge_sources", "compute_skill_evidence")
    g.add_edge("compute_skill_evidence", "detect_conflicts")
    g.add_conditional_edges(
        "detect_conflicts",
        nodes.has_conflicts,
        {"await_user": "await_user", "embed_profile": "embed_profile"},
    )
    g.add_edge("await_user", "apply_resolutions")
    g.add_edge("apply_resolutions", "embed_profile")
    g.add_edge("embed_profile", "save_version")
    g.add_edge("save_version", END)
    return g.compile(checkpointer=checkpointer)
