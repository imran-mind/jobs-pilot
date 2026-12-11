"""Single-instance lease lock in MongoDB, so two workers never run the same job at once."""

import uuid
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from app.core.clock import Clock
from app.db.client import Db

COLLECTION = "worker_locks"


class Lease:
    def __init__(self, db: Db, name: str, clock: Clock, ttl_seconds: int = 1800) -> None:
        self.coll = db[COLLECTION]
        self.name = name
        self.clock = clock
        self.ttl = timedelta(seconds=ttl_seconds)
        self.owner = uuid.uuid4().hex

    async def acquire(self) -> bool:
        now = self.clock.now()
        try:
            doc = await self.coll.find_one_and_update(
                {"_id": self.name, "$or": [{"expires_at": {"$lt": now}}, {"owner": self.owner}]},
                {"$set": {"owner": self.owner, "expires_at": now + self.ttl, "acquired_at": now}},
                upsert=True,
                return_document=True,
            )
        except DuplicateKeyError:  # held by someone else and not expired
            return False
        return doc is not None and doc.get("owner") == self.owner

    async def release(self) -> None:
        await self.coll.delete_one({"_id": self.name, "owner": self.owner})

    async def __aenter__(self) -> bool:
        return await self.acquire()

    async def __aexit__(self, *exc: object) -> None:
        await self.release()
