"""Fixed-window request counters (S61). Documents expire on their own (TTL index)."""

from datetime import datetime, timedelta

from bson import ObjectId
from pymongo import ReturnDocument

from app.core.clock import Clock
from app.db.client import Db


class RateLimitRepository:
    collection_name = "rate_limits"

    def __init__(self, db: Db, clock: Clock) -> None:
        self.coll = db[self.collection_name]
        self.clock = clock

    async def hit(
        self, key: str, window: timedelta, user_id: ObjectId | None = None
    ) -> tuple[int, datetime]:
        """Counts one request in the current window; returns (count, window_end)."""
        now = self.clock.now()
        seconds = int(window.total_seconds())
        start = int(now.timestamp()) // seconds * seconds
        end = datetime.fromtimestamp(start + seconds, tz=now.tzinfo)
        doc = await self.coll.find_one_and_update(
            {"_id": f"{key}:{start}"},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {"expires_at": end, **({"user_id": user_id} if user_id else {})},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        assert doc is not None  # upsert with ReturnDocument.AFTER
        count = doc["count"]
        assert isinstance(count, int)
        return count, end
