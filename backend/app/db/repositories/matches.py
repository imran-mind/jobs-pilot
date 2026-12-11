"""User-scoped matches. Every query filters by user_id."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.core.errors import AppError
from app.db.repositories.base import MAX_PAGE_SIZE, BaseRepository
from app.models.match import Match

# A job in one of these states is never matched (or sent) again.
LOCKED_STATUSES = ("sent", "saved", "applied", "interviewing", "offer", "rejected", "dismissed")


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
            exclude={
                "id",
                "created_at",
                "updated_at",
                "status",
                "sent_in_digest_id",
                "status_changed_at",
                "sent_at",
            }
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

    async def page(
        self,
        user_id: ObjectId,
        *,
        statuses: Sequence[str] | None = None,
        min_score: int | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> tuple[list[Match], str | None]:
        """Best first: score desc, then newest. Keyset cursor `<score>.<id>`."""
        limit = max(1, min(limit, MAX_PAGE_SIZE))
        query: dict[str, Any] = {"user_id": user_id}
        if statuses:
            query["status"] = {"$in": list(statuses)}
        if min_score is not None:
            query["score"] = {"$gte": min_score}
        if created_from or created_to:
            query["created_at"] = {
                k: v for k, v in (("$gte", created_from), ("$lt", created_to)) if v is not None
            }
        if cursor:
            score, oid = _decode(cursor)
            query["$or"] = [
                {"score": {"$lt": score}},
                {"score": score, "_id": {"$lt": oid}},
            ]
        docs = (
            await self.coll.find(query)
            .sort([("score", -1), ("_id", -1)])
            .limit(limit + 1)
            .to_list()
        )
        items = [Match.model_validate(d) for d in docs[:limit]]
        next_cursor = _encode(items[-1]) if len(docs) > limit else None
        return items, next_cursor

    async def set_status(self, user_id: ObjectId, match_id: ObjectId, status: str) -> Match | None:
        now = self.clock.now()
        if status == "applied":
            # Keep the first application date: it drives the follow-up nudge.
            await self.coll.update_one(
                {"_id": match_id, "user_id": user_id, "applied_at": None},
                {"$set": {"applied_at": now}},
            )
        return await self._update_one(
            {"_id": match_id, "user_id": user_id},
            {"status": status, "status_changed_at": now},
        )

    async def tracker(self, user_id: ObjectId, statuses: Sequence[str], limit: int) -> list[Match]:
        """Tracker board: matches in these statuses, most recently moved first."""
        docs = (
            await self.coll.find({"user_id": user_id, "status": {"$in": list(statuses)}})
            .sort([("status_changed_at", -1), ("_id", -1)])
            .limit(limit)
            .to_list()
        )
        return [Match.model_validate(d) for d in docs]

    async def set_applied_at(self, user_id: ObjectId, match_id: ObjectId, when: datetime) -> bool:
        """Test support only (e2e backdating)."""
        r = await self.coll.update_one(
            {"_id": match_id, "user_id": user_id}, {"$set": {"applied_at": when}}
        )
        return r.matched_count == 1

    async def dismiss_nudge(self, user_id: ObjectId, match_id: ObjectId) -> Match | None:
        return await self._update_one(
            {"_id": match_id, "user_id": user_id}, {"nudge_dismissed_at": self.clock.now()}
        )

    async def count_applied_since(self, user_id: ObjectId, since: datetime) -> int:
        return await self.coll.count_documents(
            {
                "user_id": user_id,
                "$or": [
                    {"applied_at": {"$gte": since}},
                    # Applied before S67 recorded applied_at.
                    {"applied_at": None, "status": "applied", "status_changed_at": {"$gte": since}},
                ],
            }
        )

    async def mark_sent(
        self, user_id: ObjectId, match_ids: Sequence[ObjectId], digest_id: ObjectId
    ) -> None:
        now = self.clock.now()
        await self.coll.update_many(
            {"user_id": user_id, "_id": {"$in": list(match_ids)}, "status": "new"},
            {"$set": {"status": "sent", "status_changed_at": now}},
        )
        await self.coll.update_many(
            {"user_id": user_id, "_id": {"$in": list(match_ids)}},
            {"$set": {"sent_in_digest_id": digest_id, "sent_at": now, "updated_at": now}},
        )

    async def claim_alert(self, user_id: ObjectId, match_id: ObjectId) -> bool:
        """Mark a new, never-sent match as sent by instant alert. False if it was already sent
        (digest or alert) or acted on, so an alert can never repeat or follow a digest."""
        now = self.clock.now()
        result = await self.coll.update_one(
            {
                "user_id": user_id,
                "_id": match_id,
                "status": "new",
                "sent_in_digest_id": None,
                "alerted_at": None,
            },
            {
                "$set": {
                    "status": "sent",
                    "status_changed_at": now,
                    "sent_at": now,
                    "alerted_at": now,
                    "updated_at": now,
                }
            },
        )
        return result.modified_count == 1

    async def release_alert(self, user_id: ObjectId, match_id: ObjectId) -> None:
        """Undo `claim_alert` when the email could not be sent, so the digest still has it."""
        await self.coll.update_one(
            {"user_id": user_id, "_id": match_id, "status": "sent", "alerted_at": {"$ne": None}},
            {"$set": {"status": "new", "sent_at": None, "alerted_at": None}},
        )

    async def count_alerted_since(self, user_id: ObjectId, since: datetime) -> int:
        return await self.coll.count_documents({"user_id": user_id, "alerted_at": {"$gte": since}})

    async def get_many(self, user_id: ObjectId, match_ids: Sequence[ObjectId]) -> list[Match]:
        docs = await self.coll.find({"user_id": user_id, "_id": {"$in": list(match_ids)}}).to_list()
        by_id = {Match.model_validate(d).oid: Match.model_validate(d) for d in docs}
        return [by_id[m] for m in match_ids if m in by_id]

    async def count_sent_since(self, user_id: ObjectId, since: datetime) -> int:
        return await self.coll.count_documents({"user_id": user_id, "sent_at": {"$gte": since}})

    async def count_status_since(self, user_id: ObjectId, status: str, since: datetime) -> int:
        return await self.coll.count_documents(
            {"user_id": user_id, "status": status, "status_changed_at": {"$gte": since}}
        )

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})


def _encode(m: Match) -> str:
    return f"{m.score}.{m.id_str}"


def _decode(cursor: str) -> tuple[int, ObjectId]:
    try:
        score, oid = cursor.split(".", 1)
        return int(score), ObjectId(oid)
    except Exception as exc:
        raise AppError("invalid_cursor", "The page cursor is invalid", 400) from exc
