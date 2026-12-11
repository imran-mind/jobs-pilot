from typing import Literal

from pydantic import BaseModel, Field


class AssessedRequirement(BaseModel):
    text: str
    kind: Literal["must", "nice"] = "must"
    status: Literal["met", "partial", "missing"]
    evidence_ids: list[str] = Field(default_factory=list)


class Assessment(BaseModel):
    """LLM output. Post-processed: invalid evidence dropped, copy limits, adjustment clamped."""

    requirements: list[AssessedRequirement] = Field(default_factory=list)
    why_fits: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    adjustment: int = 0
