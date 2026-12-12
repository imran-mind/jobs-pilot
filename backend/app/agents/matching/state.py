from typing import Any, TypedDict


class MatchingState(TypedDict, total=False):
    user_id: str
    job_ids: list[str] | None  # paste-a-job: score exactly these, no threshold or cap
    paste: bool  # with job_ids: paste-a-job mode (default True); False = normal rules
    profile: dict[str, Any]
    prefs: dict[str, Any]
    exclude_ids: list[str]
    weights: dict[str, float]  # learned per user (S66) or the defaults
    # Each entry: compact job + similarity, then filters, breakdown, requirements, score...
    candidates: list[dict[str, Any]]
    shortlist: list[dict[str, Any]]
    ranked: list[dict[str, Any]]
    stats: dict[str, Any]
    output_ref: dict[str, Any]
