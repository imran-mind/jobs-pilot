from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.preferences import Preferences, PreferencesContent


class PreferencesRepository(BaseRepository[Preferences]):
    collection_name = "preferences"
    model = Preferences

    async def get(self, user_id: ObjectId) -> Preferences | None:
        return await self._find_one({"user_id": user_id})

    async def upsert(self, user_id: ObjectId, content: PreferencesContent) -> Preferences:
        saved = await self._update_one({"user_id": user_id}, content.model_dump(), upsert=True)
        assert saved is not None
        return saved

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
