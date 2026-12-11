from datetime import datetime
from typing import Any, Literal

from app.models.base import MongoModel, PyObjectId

RunStatus = Literal["running", "needs_input", "succeeded", "failed"]
GraphName = Literal[
    "profile_ingestion", "job_ingestion", "matching", "tailoring", "digest", "score_job", "echo"
]


class AgentRun(MongoModel):
    user_id: PyObjectId | None = None
    graph: str
    thread_id: str = ""
    status: RunStatus = "running"
    step: str | None = None
    input_ref: dict[str, Any] = {}
    output_ref: dict[str, Any] = {}
    needs_input: dict[str, Any] | None = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    stats: dict[str, Any] = {}
