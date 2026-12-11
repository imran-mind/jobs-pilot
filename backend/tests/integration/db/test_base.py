import pytest
from bson import ObjectId

from app.core.errors import NotFoundError
from app.db.client import Db
from app.db.files import FileStore
from app.db.indexes import apply_indexes
from app.db.repositories.base import BaseRepository
from app.models.base import MongoModel

pytestmark = pytest.mark.integration


class Thing(MongoModel):
    user_id: ObjectId
    n: int


class ThingRepo(BaseRepository[Thing]):
    collection_name = "things"
    model = Thing


async def test_indexes_can_be_applied_twice(db: Db) -> None:
    await apply_indexes(db)
    await apply_indexes(db)
    names = [ix["name"] async for ix in await db["users"].list_indexes()]
    assert "email_unique" in names


async def test_pagination_returns_stable_pages_and_ends_with_none(db: Db) -> None:
    repo = ThingRepo(db)
    uid = ObjectId()
    for i in range(7):
        await repo._insert(Thing(user_id=uid, n=i))
    await repo._insert(Thing(user_id=ObjectId(), n=99))  # other user's data is never returned

    seen: list[int] = []
    cursor = None
    pages = 0
    while True:
        page = await repo.paginate({"user_id": uid}, cursor=cursor, limit=3)
        seen += [t.n for t in page.items]
        pages += 1
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    assert seen == [6, 5, 4, 3, 2, 1, 0]
    assert pages == 3


async def test_insert_sets_timestamps_and_id(db: Db) -> None:
    t = await ThingRepo(db)._insert(Thing(user_id=ObjectId(), n=1))
    assert t.id is not None and t.created_at is not None and t.created_at.tzinfo is not None


async def test_gridfs_round_trip(db: Db) -> None:
    store = FileStore(db)
    fid = await store.put(b"hello resume", "resume.pdf", {"user_id": "x"})
    assert await store.get(fid) == b"hello resume"
    await store.delete(fid)
    with pytest.raises(NotFoundError):
        await store.get(fid)
