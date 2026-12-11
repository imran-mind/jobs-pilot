import asyncio

import pytest
from bson import ObjectId

from app.db.client import Db
from app.db.repositories.profiles import ProfileRepository
from app.models.profile import ProfileContent

pytestmark = pytest.mark.integration


async def test_versions_increment_and_current_is_latest(db: Db) -> None:
    repo = ProfileRepository(db)
    uid = ObjectId()
    for headline in ("a", "b", "c"):
        await repo.save_new_version(uid, ProfileContent(headline=headline), f"set {headline}")
    current = await repo.get_current(uid)
    assert current is not None and current.version == 3 and current.headline == "c"
    versions = await repo.list_versions(uid)
    assert [v["version"] for v in versions] == [3, 2, 1]
    v1 = await repo.get_version(uid, 1)
    assert v1 is not None and v1.headline == "a"


async def test_concurrent_saves_get_unique_version_numbers(db: Db) -> None:
    repo = ProfileRepository(db)
    uid = ObjectId()
    await asyncio.gather(
        *(repo.save_new_version(uid, ProfileContent(headline=str(i)), "x") for i in range(6))
    )
    versions = sorted(v["version"] for v in await repo.list_versions(uid))
    assert versions == [1, 2, 3, 4, 5, 6]
    current = await repo.get_current(uid)
    assert current is not None and current.version == 6
    assert await db["profiles"].count_documents({"user_id": uid}) == 1
