"""`digests`: one per (user, local delivery date). The unique key makes sending idempotent."""

from datetime import datetime
from typing import Literal

from app.models.base import MongoModel, PyObjectId

DigestStatus = Literal["pending", "sent", "skipped_empty", "failed"]


class Digest(MongoModel):
    user_id: PyObjectId
    digest_date: str  # YYYY-MM-DD, user's local date
    scheduled_for: datetime | None = None
    sent_at: datetime | None = None
    status: DigestStatus = "pending"
    match_ids: list[PyObjectId] = []
    jobs_checked: int = 0
    threshold: int | None = None
    provider_message_id: str | None = None
    run_id: PyObjectId | None = None
    error: str | None = None
