from typing import Literal

from pydantic import BaseModel

from app.models.base import MongoModel, PyObjectId

DocumentKind = Literal["resume", "linkedin_pdf"]
ParseStatus = Literal["pending", "parsed", "failed"]


class ParseSummary(BaseModel):
    roles: int = 0
    skills: int = 0


class Document(MongoModel):
    user_id: PyObjectId
    kind: DocumentKind
    filename: str
    mime_type: str
    size_bytes: int
    gridfs_id: PyObjectId
    sha256: str
    text: str | None = None
    parse_status: ParseStatus = "pending"
    parse_error: str | None = None
    parse_summary: ParseSummary | None = None
