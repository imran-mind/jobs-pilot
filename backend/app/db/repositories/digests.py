"""User-scoped digests. Unique (user_id, digest_date) makes a day's digest send once."""

from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository, Page
from app.models.digest import Digest


class DigestRepository(BaseRepository[Digest]):
    collection_name = "digests"
    model = Digest

    async def claim(self, digest: Digest) -> tuple[Digest, bool]:
        """Insert the day's row. Returns (row, created); an existing row is returned as is."""
        try:
            return await self._insert(digest), True
        except DuplicateKeyError:
            existing = await self.for_date(digest.user_id, digest.digest_date)
            assert existing is not None
            return existing, False

    async def for_date(self, user_id: ObjectId, digest_date: str) -> Digest | None:
        return await self._find_one({"user_id": user_id, "digest_date": digest_date})

    async def get(self, user_id: ObjectId, digest_id: ObjectId) -> Digest | None:
        return await self._find_one({"_id": digest_id, "user_id": user_id})

    async def set_fields(
        self, user_id: ObjectId, digest_id: ObjectId, **fields: Any
    ) -> Digest | None:
        return await self._update_one({"_id": digest_id, "user_id": user_id}, fields)

    async def latest(self, user_id: ObjectId, *, sent_only: bool = False) -> Digest | None:
        query: dict[str, Any] = {"user_id": user_id}
        if sent_only:
            query["status"] = "sent"
        doc = await self.coll.find_one(query, sort=[("digest_date", -1)])
        return self._load(doc)

    async def recent_statuses(self, user_id: ObjectId, limit: int) -> list[str]:
        """Statuses of the latest finished digests, newest first (pending excluded)."""
        docs = (
            await self.coll.find({"user_id": user_id, "status": {"$ne": "pending"}}, {"status": 1})
            .sort("digest_date", -1)
            .limit(limit)
            .to_list()
        )
        return [str(d["status"]) for d in docs]

    async def page(self, user_id: ObjectId, cursor: str | None, limit: int) -> Page[Digest]:
        return await self.paginate({"user_id": user_id}, cursor=cursor, limit=limit)

    async def sent_since(self, user_id: ObjectId, since: datetime) -> list[Digest]:
        docs = await self.coll.find(
            {"user_id": user_id, "status": "sent", "sent_at": {"$gte": since}}
        ).to_list()
        return [Digest.model_validate(d) for d in docs]

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
