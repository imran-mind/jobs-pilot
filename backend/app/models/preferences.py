from typing import Literal

from pydantic import BaseModel, Field

from app.models.base import MongoModel, PyObjectId

WorkMode = Literal["onsite", "hybrid", "remote"]
CompanySize = Literal["1-50", "51-200", "201-1000", "1001-5000", "5000+"]
Frequency = Literal["daily", "weekdays", "weekly"]
LocationKind = Literal["city", "country", "remote_global", "remote_region"]
AuthStatus = Literal["citizen", "permit", "needs_sponsorship"]
ALL_WORK_MODES: tuple[WorkMode, ...] = ("remote", "hybrid", "onsite")


class Location(BaseModel):
    label: str
    city: str | None = None
    country_code: str | None = None
    kind: LocationKind = "city"
    region: str | None = None


class SalaryFloor(BaseModel):
    amount: int = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    period: Literal["year"] = "year"


class WorkAuthorization(BaseModel):
    country_code: str = Field(pattern=r"^[A-Z]{2}$")
    status: AuthStatus


class PreferencesContent(BaseModel):
    target_titles: list[str] = Field(default_factory=list, max_length=10)
    locations: list[Location] = Field(default_factory=list, max_length=15)
    work_modes: list[WorkMode] = Field(default_factory=lambda: list(ALL_WORK_MODES))
    salary_floor: SalaryFloor | None = None
    company_sizes: list[CompanySize] = Field(default_factory=list)
    excluded_industries: list[str] = Field(default_factory=list, max_length=30)
    excluded_companies: list[str] = Field(default_factory=list, max_length=100)
    work_authorization: list[WorkAuthorization] = Field(default_factory=list, max_length=10)
    notice_period_days: int | None = Field(default=None, ge=0, le=365)
    match_threshold: int = Field(default=75, ge=0, le=100)
    max_jobs_per_digest: Literal[5, 10, 20] = 10
    delivery_time: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    frequency: Frequency = "daily"
    tailored_resumes_enabled: bool = True
    tailor_top_k: int = Field(default=3, ge=0, le=20)
    # S68: cover letter + LinkedIn note drafts on the job page (off by default: extra LLM cost)
    outreach_drafts_enabled: bool = False
    # Instant alerts (S70): email a single job right after ingestion when it scores this high.
    instant_alerts_enabled: bool = False
    alert_threshold: int = Field(default=90, ge=80, le=100)


class Preferences(MongoModel, PreferencesContent):
    user_id: PyObjectId
