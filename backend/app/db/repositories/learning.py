from bson import ObjectId

from app.db.repositories.base import BaseRepository, to_doc
from app.models.learning import ScoringProfile, Suggestion, SuggestionStatus


class ScoringProfileRepository(BaseRepository[ScoringProfile]):
    collection_name = "scoring_profiles"
    model = ScoringProfile

    async def get(self, user_id: ObjectId) -> ScoringProfile | None:
        return await self._find_one({"user_id": user_id})

    async def save(self, profile: ScoringProfile) -> ScoringProfile:
        fields = profile.model_dump(exclude={"id", "created_at", "updated_at", "user_id"})
        saved = await self._update_one({"user_id": profile.user_id}, fields, upsert=True)
        assert saved is not None
        return saved

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})


class SuggestionRepository(BaseRepository[Suggestion]):
    collection_name = "suggestions"
    model = Suggestion

    async def add_if_new(self, s: Suggestion) -> bool:
        """Insert unless this (user, kind, key) was ever suggested. Pending ones get fresh
        evidence and wording; decided ones are left alone."""
        await self.coll.update_one(
            {"user_id": s.user_id, "kind": s.kind, "key": s.key, "status": "pending"},
            {"$set": {"evidence": s.evidence, "message": s.message, "value": s.value}},
        )
        result = await self.coll.update_one(
            {"user_id": s.user_id, "kind": s.kind, "key": s.key},
            {"$setOnInsert": self._stamp_new(to_doc(s))},
            upsert=True,
        )
        return result.upserted_id is not None

    async def list(self, user_id: ObjectId, status: SuggestionStatus | None) -> list[Suggestion]:
        query: dict[str, object] = {"user_id": user_id}
        if status:
            query["status"] = status
        docs = await self.coll.find(query).sort("_id", -1).to_list()
        return [Suggestion.model_validate(d) for d in docs]

    async def get(self, user_id: ObjectId, suggestion_id: ObjectId) -> Suggestion | None:
        return await self._find_one({"_id": suggestion_id, "user_id": user_id})

    async def decide(
        self, user_id: ObjectId, suggestion_id: ObjectId, status: SuggestionStatus
    ) -> Suggestion | None:
        return await self._update_one(
            {"_id": suggestion_id, "user_id": user_id},
            {"status": status, "decided_at": self.clock.now()},
        )
