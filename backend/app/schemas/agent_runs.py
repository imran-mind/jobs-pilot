from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.agent_run import AgentRun, RunStatus


class RunStarted(BaseModel):
    run_id: str


class AgentRunOut(BaseModel):
    id: str
    graph: str
    status: RunStatus
    step: str | None = None
    error: str | None = None
    stats: dict[str, Any] = {}
    output_ref: dict[str, Any] = {}
    needs_input: dict[str, Any] | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @classmethod
    def from_run(cls, run: AgentRun) -> "AgentRunOut":
        return cls(
            id=run.id_str,
            graph=run.graph,
            status=run.status,
            step=run.step,
            error=run.error,
            stats=run.stats,
            output_ref=run.output_ref,
            needs_input=run.needs_input,
            started_at=run.started_at,
            finished_at=run.finished_at,
        )
