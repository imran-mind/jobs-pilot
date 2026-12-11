from datetime import datetime
from typing import Any

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.llm_usage import LlmUsage


class LlmUsageRepository(BaseRepository[LlmUsage]):
    collection_name = "llm_usage"
    model = LlmUsage

    async def record(self, usage: LlmUsage) -> LlmUsage:
        return await self._insert(usage)

    async def list_for_user(self, user_id: ObjectId) -> list[LlmUsage]:
        docs = await self.coll.find({"user_id": user_id}).sort("created_at", 1).to_list()
        return [LlmUsage.model_validate(d) for d in docs]

    async def summary(self, user_id: ObjectId, since: datetime) -> list[dict[str, Any]]:
        pipeline: list[dict[str, Any]] = [
            {"$match": {"user_id": user_id, "created_at": {"$gte": since}}},
            {
                "$group": {
                    "_id": "$graph",
                    "calls": {"$sum": 1},
                    "input_tokens": {"$sum": "$input_tokens"},
                    "output_tokens": {"$sum": "$output_tokens"},
                    "cost_usd": {"$sum": "$cost_usd"},
                }
            },
            {"$sort": {"cost_usd": -1}},
        ]
        return [d async for d in await self.coll.aggregate(pipeline)]
