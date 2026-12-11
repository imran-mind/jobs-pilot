"""Tailored resume shapes (docs/agents.md §6).

`RewriteOutput` is what the LLM returns: text plus citations only. `TailoredResume` is what we
store and render; titles, companies and dates in it are copied from the profile by code.
"""

from pydantic import BaseModel, Field

from app.models.tailored_resume import (
    GroundingIssue,
    GroundingResult,
    SourcedLine,
    TailoredCertification,
    TailoredEducation,
    TailoredExperience,
    TailoredResume,
)

__all__ = [
    "GroundingIssue",
    "GroundingResult",
    "Judgement",
    "RewriteOutput",
    "RewrittenExperience",
    "SourcedLine",
    "TailoredCertification",
    "TailoredEducation",
    "TailoredExperience",
    "TailoredResume",
    "UnsupportedClaim",
]


class RewrittenExperience(BaseModel):
    experience_id: str
    bullets: list[SourcedLine] = Field(default_factory=list)


class RewriteOutput(BaseModel):
    """LLM output for `tailoring/rewrite`."""

    summary: list[SourcedLine] = Field(default_factory=list)
    experiences: list[RewrittenExperience] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list, description="profile skill names, best first")


class UnsupportedClaim(BaseModel):
    line: str = Field(description="the line's reference, e.g. 'exp_1 bullet 2' or 'summary 1'")
    claim: str
    reason: str


class Judgement(BaseModel):
    """LLM output for `tailoring/judge`."""

    unsupported: list[UnsupportedClaim] = Field(default_factory=list)
