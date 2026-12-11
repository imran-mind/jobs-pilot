from typing import Any, TypedDict


class OutreachState(TypedDict, total=False):
    user_id: str
    match_id: str
    profile: dict[str, Any]
    profile_version: int
    job: dict[str, Any]  # title, company, analysis
    evidence: list[dict[str, Any]]
    attempts: int
    draft: dict[str, Any] | None  # last OutreachContent
    issues: list[str]
    passed: bool
    stats: dict[str, Any]
    output_ref: dict[str, Any]
