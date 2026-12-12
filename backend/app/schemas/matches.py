from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.feedback import FeedbackKind, FeedbackReason
from app.models.job import CompanyInfo, Money, WorkModeOrUnknown
from app.models.match import MatchBreakdown, MatchRequirement, MatchStatus
from app.models.tailored_resume import TailoredStatus


class MatchJobOut(BaseModel):
    id: str
    title: str
    company: str
    location: str | None = None
    work_mode: WorkModeOrUnknown = "unknown"
    salary: Money | None = None
    posted_at: datetime | None = None
    apply_url: str
    source: str


class MatchJobDetailOut(MatchJobOut):
    url: str
    description_text: str = ""
    company_info: CompanyInfo = CompanyInfo()


class TailoredSummaryOut(BaseModel):
    status: TailoredStatus
    changes: int = 0


class MatchCardOut(BaseModel):
    id: str
    score: int
    job: MatchJobOut
    why_fits: list[str] = []
    gaps: list[str] = []
    status: MatchStatus
    has_tailored_resume: bool = False
    created_at: datetime | None = None


class MatchPageOut(BaseModel):
    items: list[MatchCardOut]
    next_cursor: str | None = None
    jobs_checked: int | None = Field(
        default=None, description="New jobs checked for the latest digest or matching run"
    )


class MatchDetailOut(MatchCardOut):
    job: MatchJobDetailOut
    breakdown: MatchBreakdown
    requirements: list[MatchRequirement] = []
    filters: dict[str, str] = {}
    filter_notes: dict[str, str] = {}
    profile_version: int
    tailored_resume: TailoredSummaryOut | None = None
    feedback: list[FeedbackKind] = []


class MatchStatusIn(BaseModel):
    status: Literal["saved", "applied", "interviewing", "offer", "rejected", "dismissed", "new"] = (
        Field(description="'new' undoes a status (back to 'sent' if the match was in a digest)")
    )


class MatchStatsOut(BaseModel):
    range: Literal["week"] = "week"
    sent: int
    applied: int
    good_fit: int
    tailored: int
    est_hours_saved: float


class FeedbackIn(BaseModel):
    match_id: str
    kind: FeedbackKind
    reason: FeedbackReason | None = None
    note: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    id: str
    match_id: str
    kind: FeedbackKind
    reason: FeedbackReason | None = None
    note: str | None = None
    created: bool


class TrackerCardOut(MatchCardOut):
    applied_at: datetime | None = None
    nudge: str | None = Field(default=None, description="Follow-up nudge text when one is due")


class TrackerColumnOut(BaseModel):
    id: str
    label: str
    move_to: str
    items: list[TrackerCardOut]


class TrackerOut(BaseModel):
    columns: list[TrackerColumnOut]
    nudges: int
