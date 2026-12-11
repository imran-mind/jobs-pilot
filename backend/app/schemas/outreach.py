from pydantic import BaseModel

from app.models.outreach import OutreachDraftDoc, OutreachStatus
from app.models.tailored_resume import SourcedLine


class OutreachOut(BaseModel):
    status: OutreachStatus
    run_id: str | None = None
    profile_version: int
    cover_letter: str | None = None
    linkedin_message: str | None = None
    message_chars: int | None = None
    sources: list[SourcedLine] = []  # every sentence with what it cites, for "why this?"
    error: str | None = None

    @classmethod
    def from_doc(cls, doc: OutreachDraftDoc) -> "OutreachOut":
        lines: list[SourcedLine] = []
        if doc.content:
            lines = [s for p in doc.content.cover_letter for s in p.sentences]
            lines += doc.content.linkedin_message
        return cls(
            status=doc.status,
            run_id=str(doc.run_id) if doc.run_id else None,
            profile_version=doc.profile_version,
            cover_letter=doc.cover_letter,
            linkedin_message=doc.linkedin_message,
            message_chars=len(doc.linkedin_message) if doc.linkedin_message else None,
            sources=lines,
            error=doc.error,
        )
