from pydantic import BaseModel

from app.models.insights import SkillGap


class SkillGapsOut(BaseModel):
    week_start: str
    jobs_considered: int
    min_jobs: int  # liked/applied jobs needed before we say anything
    gaps: list[SkillGap]
