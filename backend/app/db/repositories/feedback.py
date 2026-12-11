"""User-scoped feedback. One row per (user, match, kind): repeated clicks are idempotent."""

from datetime import datetime
from typing import Any

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.feedback import Feedback


class FeedbackRepository(BaseRepository[Feedback]):
    collection_name = "feedback"
    model = Feedback

    async def record(self, fb: Feedback) -> tuple[Feedback, bool]:
        """Upsert by (user, match, kind). Returns (row, created). A later reason/note wins."""
        now = self.clock.now()
        update: dict[str, Any] = {
            "$setOnInsert": {
                "user_id": fb.user_id,
                "match_id": fb.match_id,
                "kind": fb.kind,
                "created_at": now,
            },
            "$set": {"job_id": fb.job_id, "channel": fb.channel, "updated_at": now},
        }
        if fb.reason is not None:
            update["$set"]["reason"] = fb.reason
        if fb.note is not None:
            update["$set"]["note"] = fb.note
        before = await self.coll.find_one_and_update(
            {"user_id": fb.user_id, "match_id": fb.match_id, "kind": fb.kind},
            update,
            upsert=True,
            return_document=False,
        )
        doc = await self.coll.find_one(
            {"user_id": fb.user_id, "match_id": fb.match_id, "kind": fb.kind}
        )
        loaded = self._load(doc)
        assert loaded is not None
        return loaded, before is None

    async def for_match(self, user_id: ObjectId, match_id: ObjectId) -> list[Feedback]:
        docs = await self.coll.find({"user_id": user_id, "match_id": match_id}).to_list()
        return [Feedback.model_validate(d) for d in docs]

    async def count_since(self, user_id: ObjectId, kind: str, since: datetime) -> int:
        return await self.coll.count_documents(
            {"user_id": user_id, "kind": kind, "created_at": {"$gte": since}}
        )

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
