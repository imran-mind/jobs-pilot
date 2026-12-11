from typing import Literal

from pydantic import BaseModel

from app.models.tailored_resume import Change, TailoredResume, TailoredResumeDoc, TailoredStatus


class GroundingOut(BaseModel):
    passed: bool
    attempts: int


class TailoredResumeOut(BaseModel):
    """`pending` while the run works; `ready` (tailored, grounded) or `fallback` (the original
    resume, reordered only, because no grounded rewrite passed); `failed` on errors."""

    status: TailoredStatus
    run_id: str | None = None
    profile_version: int
    content: TailoredResume | None = None
    changes: list[Change] = []
    grounding: GroundingOut
    formats: list[Literal["pdf", "docx"]] = []
    error: str | None = None

    @classmethod
    def from_doc(cls, doc: TailoredResumeDoc) -> "TailoredResumeOut":
        formats: list[Literal["pdf", "docx"]] = []
        if doc.files.pdf_gridfs_id:
            formats.append("pdf")
        if doc.files.docx_gridfs_id:
            formats.append("docx")
        return cls(
            status=doc.status,
            run_id=str(doc.run_id) if doc.run_id else None,
            profile_version=doc.profile_version,
            content=doc.content,
            changes=doc.changes,
            grounding=GroundingOut(passed=doc.grounding.passed, attempts=doc.grounding.attempts),
            formats=formats,
            error=doc.error,
        )
