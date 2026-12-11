from typing import Any, TypedDict


class ProfileIngestionState(TypedDict, total=False):
    user_id: str
    resume_doc_id: str
    linkedin_doc_id: str | None
    linkedin_url: str | None
    resume_text: str
    linkedin_text: str | None
    resume_parsed: dict[str, Any]
    linkedin_parsed: dict[str, Any] | None
    draft: dict[str, Any]
    resolutions: dict[str, str | None]
    embedding: list[float]
    version: int
    stats: dict[str, Any]
    output_ref: dict[str, Any]
