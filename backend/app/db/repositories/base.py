"""Shared repository helpers: id mapping, model (de)serialisation, timestamps, pagination."""

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

from app.core.clock import Clock, SystemClock
from app.core.errors import AppError
from app.db.client import Db
from app.models.base import MongoModel

MAX_PAGE_SIZE = 50


def to_object_id(value: str | ObjectId) -> ObjectId | None:
    """Parse an id coming from the outside world. Returns None if invalid (callers 404)."""
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def to_doc(model: MongoModel, *, exclude: set[str] | None = None) -> dict[str, Any]:
    doc = model.model_dump(by_alias=True, exclude=exclude)
    if doc.get("_id") is None:
        doc.pop("_id", None)
    return doc


def encode_cursor(oid: ObjectId) -> str:
    return base64.urlsafe_b64encode(oid.binary).decode().rstrip("=")


def decode_cursor(cursor: str) -> ObjectId:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        return ObjectId(raw)
    except Exception as exc:
        raise AppError("invalid_cursor", "The page cursor is invalid", 400) from exc


@dataclass
class Page[T]:
    items: list[T]
    next_cursor: str | None


class BaseRepository[M: MongoModel]:
    collection_name: str
    model: type[M]

    def __init__(self, db: Db, clock: Clock | None = None) -> None:
        self.db = db
        self.coll = db[self.collection_name]
        self.clock = clock or SystemClock()

    def _load(self, doc: Mapping[str, Any] | None) -> M | None:
        return None if doc is None else self.model.model_validate(doc)

    def _stamp_new(self, doc: dict[str, Any]) -> dict[str, Any]:
        now = self.clock.now()
        doc["created_at"] = doc.get("created_at") or now
        doc["updated_at"] = now
        return doc

    async def _insert(self, model: M) -> M:
        doc = self._stamp_new(to_doc(model))
        result = await self.coll.insert_one(doc)
        doc["_id"] = result.inserted_id
        return self.model.model_validate(doc)

    async def _find_one(self, query: Mapping[str, Any]) -> M | None:
        return self._load(await self.coll.find_one(query))

    async def _update_one(
        self, query: Mapping[str, Any], set_fields: Mapping[str, Any], *, upsert: bool = False
    ) -> M | None:
        update: dict[str, Any] = {"$set": {**set_fields, "updated_at": self.clock.now()}}
        if upsert:
            update["$setOnInsert"] = {"created_at": self.clock.now()}
        doc = await self.coll.find_one_and_update(
            query, update, upsert=upsert, return_document=True
        )
        return self._load(doc)

    async def paginate(
        self,
        query: Mapping[str, Any],
        *,
        cursor: str | None,
        limit: int,
    ) -> Page[M]:
        """Newest first by `_id`. Stable under inserts because ObjectIds increase."""
        limit = max(1, min(limit, MAX_PAGE_SIZE))
        q: dict[str, Any] = dict(query)
        if cursor:
            q["_id"] = {"$lt": decode_cursor(cursor)}
        docs = await self.coll.find(q).sort("_id", -1).limit(limit + 1).to_list()
        items = [self.model.model_validate(d) for d in docs[:limit]]
        next_cursor = None
        if len(docs) > limit:
            last_id = docs[limit - 1]["_id"]
            assert isinstance(last_id, ObjectId)
            next_cursor = encode_cursor(last_id)
        return Page(items=items, next_cursor=next_cursor)
