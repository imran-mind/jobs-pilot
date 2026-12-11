from typing import Any, TypedDict


class JobAnalysisState(TypedDict, total=False):
    job_id: str
    title: str
    company: str
    location: str
    content_hash: str
    description: str
    text: str
    extraction: dict[str, Any]
    analysis: dict[str, Any]
