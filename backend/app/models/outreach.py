"""`outreach_drafts` (S68): a cover letter and a LinkedIn message for one match.

Same rule as tailored resumes: every sentence cites profile items (or `job` for lines that
only restate the job). We draft; the user copies and sends. Nothing is ever sent for them.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.models.base import MongoModel, PyObjectId
from app.models.tailored_resume import SourcedLine

OutreachStatus = Literal["pending", "ready", "failed"]


class OutreachParagraph(BaseModel):
    sentences: list[SourcedLine] = Field(default_factory=list)


class OutreachContent(BaseModel):
    cover_letter: list[OutreachParagraph] = Field(default_factory=list)
    linkedin_message: list[SourcedLine] = Field(default_factory=list)


class OutreachDraftDoc(MongoModel):
    user_id: PyObjectId
    match_id: PyObjectId
    job_id: PyObjectId
    profile_version: int
    status: OutreachStatus = "pending"
    content: OutreachContent | None = None
    cover_letter: str | None = None  # rendered, ready to copy
    linkedin_message: str | None = None
    attempts: int = 0
    run_id: PyObjectId | None = None
    error: str | None = None
