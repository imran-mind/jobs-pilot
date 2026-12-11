from datetime import datetime

from pydantic import BaseModel

from app.models.digest import DigestStatus
from app.schemas.matches import MatchCardOut


class DigestOut(BaseModel):
    id: str
    digest_date: str
    status: DigestStatus
    sent_at: datetime | None = None
    match_count: int
    jobs_checked: int
    threshold: int | None = None


class DigestPageOut(BaseModel):
    items: list[DigestOut]
    next_cursor: str | None = None


class DigestDetailOut(DigestOut):
    matches: list[MatchCardOut] = []
