from typing import Any, TypedDict


class ScoreJobState(TypedDict, total=False):
    user_id: str
    job_id: str
    match_id: str | None
    stats: dict[str, Any]
    output_ref: dict[str, Any]
