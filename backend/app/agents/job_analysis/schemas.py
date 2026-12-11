from typing import Literal

from pydantic import BaseModel, Field

from app.models.job import SalaryPeriod, Seniority, WorkModeOrUnknown


class SalaryOut(BaseModel):
    amount_min: float | None = None
    amount_max: float | None = None
    currency: str = Field(description="ISO 4217 code, e.g. INR, USD, EUR")
    period: SalaryPeriod = "year"


class JDExtraction(BaseModel):
    """What the analysis model returns. Skill strings are canonicalised afterwards."""

    seniority: Seniority | None = None
    min_years: float | None = Field(default=None, ge=0, le=40)
    must_have_skills: list[str] = Field(default_factory=list, max_length=20)
    nice_to_have_skills: list[str] = Field(default_factory=list, max_length=20)
    domain: list[str] = Field(default_factory=list, max_length=6)
    responsibilities: list[str] = Field(default_factory=list, max_length=10)
    work_mode: WorkModeOrUnknown = "unknown"
    visa_sponsorship: bool | None = None
    salary: SalaryOut | None = None


AnalysisOutcome = Literal["analyzed", "skipped", "failed"]
