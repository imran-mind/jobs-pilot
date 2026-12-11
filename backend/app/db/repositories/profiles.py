import contextlib
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository, to_doc
from app.models.profile import Profile, ProfileContent


class ProfileRepository(BaseRepository[Profile]):
    collection_name = "profiles"
    model = Profile

    async def get_current(self, user_id: ObjectId) -> Profile | None:
        return await self._find_one({"user_id": user_id})

    async def save_new_version(
        self,
        user_id: ObjectId,
        content: ProfileContent,
        change_summary: str,
        embedding: list[float] | None = None,
        max_retries: int = 5,
    ) -> Profile:
        """Append an immutable version and make it current. The unique (user_id, version)
        index makes concurrent saves safe: the loser retries with the next number."""
        versions = self.db["profile_versions"]
        for _ in range(max_retries):
            latest = await versions.find_one(
                {"user_id": user_id}, sort=[("version", -1)], projection={"version": 1}
            )
            version = int(latest["version"]) + 1 if latest else 1  # type: ignore[call-overload]
            now = self.clock.now()
            profile = Profile(
                **content.model_dump(),
                user_id=user_id,
                version=version,
                embedding=embedding,
                change_summary=change_summary,
                created_at=now,
                updated_at=now,
            )
            doc = to_doc(profile)
            try:
                await versions.insert_one(dict(doc))
            except DuplicateKeyError:
                continue
            # DuplicateKeyError here means a newer version is already current.
            with contextlib.suppress(DuplicateKeyError):
                await self.coll.replace_one(
                    {"user_id": user_id, "version": {"$lt": version}}, doc, upsert=True
                )
            current = await self.get_current(user_id)
            assert current is not None
            return current
        raise RuntimeError("could not save profile version")

    async def list_versions(self, user_id: ObjectId) -> list[dict[str, Any]]:
        cursor = (
            self.db["profile_versions"]
            .find(
                {"user_id": user_id},
                {"version": 1, "created_at": 1, "change_summary": 1, "_id": 0},
            )
            .sort("version", -1)
        )
        return [d async for d in cursor]

    async def get_version(self, user_id: ObjectId, version: int) -> Profile | None:
        doc = await self.db["profile_versions"].find_one({"user_id": user_id, "version": version})
        return self._load(doc)

    async def set_contact_field(self, user_id: ObjectId, field: str, value: Any) -> None:
        await self.coll.update_one({"user_id": user_id}, {"$set": {f"contact.{field}": value}})

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
        await self.db["profile_versions"].delete_many({"user_id": user_id})
