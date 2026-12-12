"""`tailored_resumes`: one per (user, match). Content lines cite profile item ids (rule 1)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models.base import MongoModel, PyObjectId


class SourcedLine(BaseModel):
    """One bullet or summary sentence. Every line must cite at least one profile item id."""

    text: str = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)


class TailoredExperience(BaseModel):
    experience_id: str
    title: str
    company: str
    start: str | None = None
    end: str | None = None
    location: str | None = None
    bullets: list[SourcedLine] = Field(default_factory=list)


class TailoredEducation(BaseModel):
    source_id: str
    institution: str
    degree: str | None = None
    start: str | None = None
    end: str | None = None


class TailoredCertification(BaseModel):
    source_id: str
    name: str
    issuer: str | None = None
    date: str | None = None


class TailoredResume(BaseModel):
    """Mirrors the profile sections. Contact details are not stored here (added at render)."""

    headline: str | None = None
    summary: list[SourcedLine] = Field(default_factory=list)
    experiences: list[TailoredExperience] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    education: list[TailoredEducation] = Field(default_factory=list)
    certifications: list[TailoredCertification] = Field(default_factory=list)


IssueKind = Literal[
    "unknown_source",
    "missing_source",
    "number_not_in_source",
    "skill_not_in_profile",
    "skill_not_in_source",
    "fact_mismatch",
    "unknown_experience",
    "unsupported_claim",
    "length",  # outreach drafts (S68)
]


class GroundingIssue(BaseModel):
    kind: IssueKind
    where: str
    message: str


class GroundingResult(BaseModel):
    passed: bool
    issues: list[GroundingIssue] = Field(default_factory=list)


TailoredStatus = Literal["pending", "ready", "failed", "fallback"]


class Change(BaseModel):
    what: str
    source: str
    source_ids: list[str] = []


class Grounding(BaseModel):
    passed: bool = False
    issues: list[str] = []
    attempts: int = 0


class ResumeFiles(BaseModel):
    pdf_gridfs_id: PyObjectId | None = None
    docx_gridfs_id: PyObjectId | None = None


class TailoredResumeDoc(MongoModel):
    user_id: PyObjectId
    match_id: PyObjectId
    job_id: PyObjectId
    profile_version: int
    status: TailoredStatus = "pending"
    content: TailoredResume | None = None
    changes: list[Change] = []
    grounding: Grounding = Grounding()
    files: ResumeFiles = ResumeFiles()
    model: str | None = None
    run_id: PyObjectId | None = None
    error: str | None = None
