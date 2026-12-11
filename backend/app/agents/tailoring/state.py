from typing import Any, TypedDict


class TailoringState(TypedDict, total=False):
    user_id: str
    match_id: str
    job_id: str
    profile: dict[str, Any]
    profile_version: int
    job: dict[str, Any]  # title, company, analysis
    evidence: list[dict[str, Any]]
    attempts: int
    draft: dict[str, Any] | None  # last RewriteOutput
    unknown_experiences: list[str]
    tailored: dict[str, Any] | None  # TailoredResume
    issues: list[str]
    passed: bool
    status: str  # "ready" | "fallback"
    files: dict[str, str]
    changes: list[dict[str, Any]]
    stats: dict[str, Any]
    output_ref: dict[str, Any]
