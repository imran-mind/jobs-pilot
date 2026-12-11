"""User-scoped outreach drafts (S68). One row per (user, match)."""

from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository
from app.models.outreach import OutreachDraftDoc


class OutreachRepository(BaseRepository[OutreachDraftDoc]):
    collection_name = "outreach_drafts"
    model = OutreachDraftDoc

    async def get_for_match(self, user_id: ObjectId, match_id: ObjectId) -> OutreachDraftDoc | None:
        return await self._find_one({"user_id": user_id, "match_id": match_id})

    async def claim(self, doc: OutreachDraftDoc) -> tuple[OutreachDraftDoc, bool]:
        try:
            return await self._insert(doc), True
        except DuplicateKeyError:
            existing = await self.get_for_match(doc.user_id, doc.match_id)
            assert existing is not None
            return existing, False

    async def set_fields(
        self, user_id: ObjectId, match_id: ObjectId, **fields: Any
    ) -> OutreachDraftDoc | None:
        return await self._update_one({"user_id": user_id, "match_id": match_id}, fields)

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
