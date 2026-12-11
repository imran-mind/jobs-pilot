"""User-scoped matches. Every query filters by user_id."""

from collections.abc import Sequence
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository
from app.models.match import Match

# A job in one of these states is never matched (or sent) again.
LOCKED_STATUSES = ("sent", "saved", "applied", "dismissed")


class MatchRepository(BaseRepository[Match]):
    collection_name = "matches"
    model = Match

    async def get(self, user_id: ObjectId, match_id: ObjectId) -> Match | None:
        return await self._find_one({"_id": match_id, "user_id": user_id})

    async def get_for_job(self, user_id: ObjectId, job_id: ObjectId) -> Match | None:
        return await self._find_one({"user_id": user_id, "job_id": job_id})

    async def excluded_job_ids(self, user_id: ObjectId) -> set[ObjectId]:
        """Jobs already sent, acted on or dismissed: never shown again as new."""
        cursor = self.coll.find(
            {
                "user_id": user_id,
                "$or": [
                    {"status": {"$in": list(LOCKED_STATUSES)}},
                    {"sent_in_digest_id": {"$ne": None}},
                ],
            },
            {"job_id": 1},
        )
        return {ObjectId(str(d["job_id"])) async for d in cursor}

    async def upsert_scored(self, match: Match) -> Match:
        """Insert or refresh a `new` match. Matches already sent or acted on are left alone."""
        fields = match.model_dump(
            exclude={"id", "created_at", "updated_at", "status", "sent_in_digest_id"}
        )
        now = self.clock.now()
        try:
            doc = await self._upsert_unlocked(match, fields, now)
        except DuplicateKeyError:  # exists but locked (sent / acted on): keep it as it is
            existing = await self.get_for_job(match.user_id, match.job_id)
            assert existing is not None
            return existing
        assert doc is not None
        return Match.model_validate(doc)

    async def _upsert_unlocked(
        self, match: Match, fields: dict[str, Any], now: Any
    ) -> dict[str, Any] | None:
        return await self.coll.find_one_and_update(
            {
                "user_id": match.user_id,
                "job_id": match.job_id,
                "status": {"$nin": list(LOCKED_STATUSES)},
                "sent_in_digest_id": None,
            },
            {
                "$set": {**fields, "updated_at": now},
                "$setOnInsert": {"created_at": now, "status": "new", "sent_in_digest_id": None},
            },
            upsert=True,
            return_document=True,
        )

    async def scores_since(self, user_id: ObjectId, since: Any) -> list[int]:
        docs = await self.coll.find(
            {"user_id": user_id, "created_at": {"$gte": since}}, {"score": 1}
        ).to_list()
        return [int(str(d["score"])) for d in docs]

    async def list_for_user(
        self, user_id: ObjectId, *, statuses: Sequence[str] | None = None, limit: int = 50
    ) -> list[Match]:
        query: dict[str, Any] = {"user_id": user_id}
        if statuses:
            query["status"] = {"$in": list(statuses)}
        docs = await self.coll.find(query).sort("score", -1).limit(limit).to_list()
        return [Match.model_validate(d) for d in docs]

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
