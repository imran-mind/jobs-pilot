"""Graph name -> builder. Builders are imported lazily to keep startup light."""

import importlib
from collections.abc import Callable
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph

from app.agents.deps import Deps

type Builder = Callable[[Deps, BaseCheckpointSaver[Any] | None], CompiledStateGraph[Any]]

GRAPHS: dict[str, str] = {
    "echo": "app.agents.echo.graph",
    "profile_ingestion": "app.agents.profile_ingestion.graph",
    "job_analysis": "app.agents.job_analysis.graph",
    "job_ingestion": "app.agents.job_ingestion.graph",
    "matching": "app.agents.matching.graph",
    "tailoring": "app.agents.tailoring.graph",
    "outreach": "app.agents.outreach.graph",
    "digest": "app.agents.digest.graph",
    "score_job": "app.agents.score_job.graph",
}


def get_builder(name: str) -> Builder:
    module = importlib.import_module(GRAPHS[name])
    builder: Builder = module.build_graph
    return builder
