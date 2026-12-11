"""User-scoped tailored resumes. Every query filters by user_id."""

from datetime import datetime
from typing import Any, cast

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository
from app.models.tailored_resume import TailoredResumeDoc


class TailoredResumeRepository(BaseRepository[TailoredResumeDoc]):
    collection_name = "tailored_resumes"
    model = TailoredResumeDoc

    async def get_for_match(
        self, user_id: ObjectId, match_id: ObjectId
    ) -> TailoredResumeDoc | None:
        return await self._find_one({"user_id": user_id, "match_id": match_id})

    async def claim(self, doc: TailoredResumeDoc) -> tuple[TailoredResumeDoc, bool]:
        """Insert a pending row unless one exists. Returns (row, created)."""
        try:
            return await self._insert(doc), True
        except DuplicateKeyError:
            existing = await self.get_for_match(doc.user_id, doc.match_id)
            assert existing is not None
            return existing, False

    async def restart(
        self, user_id: ObjectId, match_id: ObjectId, **fields: Any
    ) -> TailoredResumeDoc | None:
        """Reset a failed (or outdated) row to pending for a new run."""
        return await self._update_one(
            {"user_id": user_id, "match_id": match_id},
            {"status": "pending", "error": None, **fields},
        )

    async def set_fields(
        self, user_id: ObjectId, match_id: ObjectId, **fields: Any
    ) -> TailoredResumeDoc | None:
        return await self._update_one({"user_id": user_id, "match_id": match_id}, fields)

    async def count_done_since(self, user_id: ObjectId, since: datetime) -> int:
        return await self.coll.count_documents(
            {
                "user_id": user_id,
                "status": {"$in": ["ready", "fallback"]},
                "updated_at": {"$gte": since},
            }
        )

    async def file_ids_for_user(self, user_id: ObjectId) -> list[ObjectId]:
        ids: list[ObjectId] = []
        async for d in self.coll.find({"user_id": user_id}, {"files": 1}):
            files = cast(dict[str, Any], d.get("files") or {})
            for key in ("pdf_gridfs_id", "docx_gridfs_id"):
                value = files.get(key)
                if value is not None:
                    ids.append(ObjectId(str(value)))
        return ids

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
