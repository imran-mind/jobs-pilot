"""Job analysis graph: clean_description → analyze_jd → normalize_skills → save.

Embedding happens afterwards in batches (app/services/job_pipeline.py)."""

from functools import partial
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps
from app.agents.job_analysis import nodes
from app.agents.job_analysis.state import JobAnalysisState


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    g = StateGraph(JobAnalysisState)
    g.add_node("clean_description", nodes.clean_description)
    g.add_node("analyze_jd", partial(nodes.analyze_jd, deps=deps))
    g.add_node("normalize_skills", partial(nodes.normalize_skills, deps=deps))
    g.add_node("save", partial(nodes.save, deps=deps))
    g.add_edge(START, "clean_description")
    g.add_edge("clean_description", "analyze_jd")
    g.add_edge("analyze_jd", "normalize_skills")
    g.add_edge("normalize_skills", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer)
