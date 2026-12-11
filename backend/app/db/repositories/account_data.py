"""Every user-owned document, for export and delete (S59). Walks `app/db/user_data.py`."""

import json
from collections.abc import AsyncIterator
from typing import Any

from bson import ObjectId
from bson.json_util import JSONMode, JSONOptions, dumps
from pymongo.asynchronous.collection import AsyncCollection

from app.core.clock import Clock
from app.db.client import Db
from app.db.user_data import (
    CHECKPOINT_COLLECTIONS,
    EMAIL_COLLECTIONS,
    GRIDFS_BUCKETS,
    USER_COLLECTIONS,
    UserCollection,
)

_JSON = JSONOptions(json_mode=JSONMode.RELAXED)


def _query(c: UserCollection, user_id: ObjectId) -> dict[str, Any]:
    return {c.key: user_id if c.id_type == "oid" else str(user_id)}


def _drop(doc: dict[str, Any], path: str) -> None:
    head, _, rest = path.partition(".")
    if rest:
        inner = doc.get(head)
        if isinstance(inner, dict):
            _drop(inner, rest)
    else:
        doc.pop(head, None)


async def _docs(
    coll: AsyncCollection[Any], query: dict[str, Any], omit: tuple[str, ...]
) -> list[Any]:
    out = []
    async for doc in coll.find(query).sort("_id", 1):
        for path in omit:
            _drop(doc, path)
        out.append(doc)
    return out


class AccountDataRepository:
    def __init__(self, db: Db, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    async def export(self, user_id: ObjectId) -> AsyncIterator[str]:
        """JSON object, one section at a time. Matches carry their job."""
        yield '{"exported_at": ' + json.dumps(self.clock.now().isoformat())
        for c in USER_COLLECTIONS:
            if c.export_as is None:
                continue
            docs = await _docs(self.db[c.name], _query(c, user_id), c.omit)
            if c.name == "users":
                value: Any = docs[0] if docs else None
            elif c.name == "matches":
                value = await self._with_jobs(docs)
            else:
                value = docs
            yield f", {json.dumps(c.export_as)}: {dumps(value, json_options=_JSON)}"
        yield "}\n"

    async def _with_jobs(self, matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ids = list({m["job_id"] for m in matches if m.get("job_id")})
        jobs = {
            j["_id"]: j
            async for j in self.db["jobs"].find(
                {"_id": {"$in": ids}},
                {
                    "title": 1,
                    "company": 1,
                    "locations": 1,
                    "work_mode": 1,
                    "salary": 1,
                    "url": 1,
                    "apply_url": 1,
                    "source": 1,
                    "posted_at": 1,
                },
            )
        }
        return [{**m, "job": jobs.get(m.get("job_id"))} for m in matches]

    async def delete(self, user_id: ObjectId, email: str) -> dict[str, int]:
        """Every registered collection, GridFS files, checkpoints and sign-in data."""
        run_ids = [
            str(r["_id"])
            async for r in self.db["agent_runs"].find({"user_id": user_id}, {"_id": 1})
        ]
        if run_ids:
            for name in CHECKPOINT_COLLECTIONS:
                await self.db[name].delete_many({"thread_id": {"$in": run_ids}})
        for bucket in GRIDFS_BUCKETS:
            files = [
                f["_id"]
                async for f in self.db[f"{bucket}.files"].find(
                    {"metadata.user_id": str(user_id)}, {"_id": 1}
                )
            ]
            if files:
                await self.db[f"{bucket}.chunks"].delete_many({"files_id": {"$in": files}})
        counts: dict[str, int] = {}
        # Users last, so a failure part-way leaves the account able to retry the delete.
        for c in sorted(USER_COLLECTIONS, key=lambda c: c.name == "users"):
            res = await self.db[c.name].delete_many(_query(c, user_id))
            counts[c.name] = res.deleted_count
        for name in EMAIL_COLLECTIONS:
            await self.db[name].delete_many({"email": email})
        return counts
