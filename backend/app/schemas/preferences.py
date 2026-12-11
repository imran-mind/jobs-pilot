from pydantic import BaseModel, Field

from app.models.preferences import PreferencesContent


class PreferencesOut(PreferencesContent):
    saved: bool = Field(description="False while these are suggested defaults")


class PauseIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=365)


class ThresholdPoint(BaseModel):
    threshold: int
    est_jobs_per_day: float


class ThresholdPreview(BaseModel):
    threshold: int
    est_jobs_per_day: float
    by_threshold: list[ThresholdPoint]
    basis: str = Field(description="'matches' or 'estimate'")
