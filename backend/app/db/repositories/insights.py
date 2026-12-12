"""User-scoped weekly skill-gap insights (S69)."""

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.insights import SkillInsight


class SkillInsightRepository(BaseRepository[SkillInsight]):
    collection_name = "skill_insights"
    model = SkillInsight

    async def get_week(self, user_id: ObjectId, week_start: str) -> SkillInsight | None:
        return await self._find_one({"user_id": user_id, "week_start": week_start})

    async def save(self, insight: SkillInsight) -> SkillInsight:
        fields = insight.model_dump(exclude={"id", "created_at", "updated_at", "user_id"})
        saved = await self._update_one(
            {"user_id": insight.user_id, "week_start": insight.week_start}, fields, upsert=True
        )
        assert saved is not None
        return saved

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
