"""Weekly skill-gap insights (S69): skills common in jobs the user liked or applied to that
are missing from their profile."""

from datetime import datetime

from pydantic import BaseModel

from app.models.base import MongoModel, PyObjectId


class SkillGap(BaseModel):
    skill: str  # display name
    canonical: str
    count: int  # liked/applied jobs that ask for it
    share: float  # count / jobs_considered
    message: str


class SkillInsight(MongoModel):
    """One per user per week (`week_start` = Monday in the user's timezone)."""

    user_id: PyObjectId
    week_start: str  # YYYY-MM-DD
    jobs_considered: int = 0
    gaps: list[SkillGap] = []
    computed_at: datetime | None = None
