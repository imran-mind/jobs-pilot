"""`matches`: one per (user, job) that was scored and passed the hard filters."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.base import MongoModel, PyObjectId

MatchStatus = Literal[
    "new", "sent", "saved", "applied", "interviewing", "offer", "rejected", "dismissed"
]
# "fail" only on a job the user pasted (S36): those matches never go into a digest.
FilterOutcome = Literal["pass", "unknown", "fail"]


class MatchRequirement(BaseModel):
    text: str
    kind: Literal["must", "nice"]
    status: Literal["met", "partial", "missing"]
    evidence_ids: list[str] = []


class MatchBreakdown(BaseModel):
    skills: int
    seniority: int
    domain: int
    semantic: int
    llm_adjustment: int = 0
    stale_penalty: int = 0


class Match(MongoModel):
    user_id: PyObjectId
    job_id: PyObjectId
    profile_version: int
    score: int
    breakdown: MatchBreakdown
    filters: dict[str, FilterOutcome] = {}
    filter_notes: dict[str, str] = {}
    why_fits: list[str] = []
    gaps: list[str] = []
    requirements: list[MatchRequirement] = []
    status: MatchStatus = "new"
    sent_in_digest_id: PyObjectId | None = None
    run_id: PyObjectId | None = None
    job_posted_at: datetime | None = None
    status_changed_at: datetime | None = None
    applied_at: datetime | None = None  # first time it reached "applied" (tracker, S67)
    nudge_dismissed_at: datetime | None = None  # follow-up nudge done or dismissed
    sent_at: datetime | None = None
    alerted_at: datetime | None = None  # sent on its own as an instant alert (S70)
