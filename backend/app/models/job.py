"""Shared job pool (`jobs`) and ATS board registry (`company_boards`). Not user-owned,
except user-submitted jobs which carry `submitted_by`. See docs/data-model.md."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.base import MongoModel, PyObjectId

SourceName = Literal["adzuna", "greenhouse", "lever", "ashby", "fixtures", "user_submitted"]
WorkModeOrUnknown = Literal["onsite", "hybrid", "remote", "unknown"]
SalaryPeriod = Literal["year", "month", "day", "hour"]
JobStatus = Literal["active", "closed"]
BoardProvider = Literal["greenhouse", "lever", "ashby"]
Seniority = Literal[
    "intern", "junior", "mid", "senior", "staff", "principal", "manager", "director"
]

# Bump when JDAnalysis changes shape or the analysis prompt changes meaningfully.
ANALYSIS_SCHEMA_VERSION = 1


class Money(BaseModel):
    amount_min: float | None = None
    amount_max: float | None = None
    currency: str
    period: SalaryPeriod = "year"


class JobLocation(BaseModel):
    raw: str
    city: str | None = None
    region: str | None = None
    country_code: str | None = None


class CompanyInfo(BaseModel):
    about: str | None = None
    size: str | None = None
    industry: str | None = None
    website: str | None = None


class Quality(BaseModel):
    is_stale: bool = False
    is_suspected_scam: bool = False
    reasons: list[str] = []


class SkillRef(BaseModel):
    name: str
    canonical: str


class JDAnalysis(BaseModel):
    schema_version: int = ANALYSIS_SCHEMA_VERSION
    seniority: Seniority | None = None
    min_years: float | None = None
    must_have_skills: list[SkillRef] = []
    nice_to_have_skills: list[SkillRef] = []
    domain: list[str] = []
    responsibilities: list[str] = []
    work_mode: WorkModeOrUnknown = "unknown"
    visa_sponsorship: bool | None = None
    salary: Money | None = None
    model: str | None = None
    analyzed_at: datetime | None = None
    content_hash: str | None = None


class NormalizedJob(BaseModel):
    """What every connector produces; maps 1:1 onto `jobs` fields."""

    source: SourceName
    source_job_id: str
    url: str
    apply_url: str
    title: str
    title_normalized: str
    company: str
    company_normalized: str
    company_info: CompanyInfo = CompanyInfo()
    locations: list[JobLocation] = []
    work_mode: WorkModeOrUnknown = "unknown"
    salary: Money | None = None
    description_html: str = ""
    description_text: str = ""
    posted_at: datetime | None = None
    content_hash: str = ""
    fingerprint: str = ""


class Job(MongoModel, NormalizedJob):
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    duplicate_of: PyObjectId | None = None
    repost_count: int = 0
    quality: Quality = Quality()
    analysis: JDAnalysis | None = None
    embedding: list[float] | None = Field(default=None, repr=False)
    status: JobStatus = "active"
    closed_at: datetime | None = None
    submitted_by: PyObjectId | None = None


class CompanyBoard(MongoModel):
    provider: BoardProvider
    board_token: str
    company: str
    enabled: bool = True
    regions: list[str] = []
    last_polled_at: datetime | None = None
    last_error: str | None = None
