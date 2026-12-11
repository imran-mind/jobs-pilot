from typing import Any

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.agent_run import AgentRun


class AgentRunRepository(BaseRepository[AgentRun]):
    collection_name = "agent_runs"
    model = AgentRun

    async def create(self, run: AgentRun) -> AgentRun:
        run.started_at = run.started_at or self.clock.now()
        created = await self._insert(run)
        await self.coll.update_one({"_id": created.oid}, {"$set": {"thread_id": created.id_str}})
        created.thread_id = created.id_str
        return created

    async def get(self, run_id: ObjectId) -> AgentRun | None:
        return await self._find_one({"_id": run_id})

    async def get_for_user(self, run_id: ObjectId, user_id: ObjectId) -> AgentRun | None:
        return await self._find_one({"_id": run_id, "user_id": user_id})

    async def update(self, run_id: ObjectId, **fields: Any) -> AgentRun | None:
        return await self._update_one({"_id": run_id}, fields)

    async def latest_for_user(self, user_id: ObjectId, graph: str) -> AgentRun | None:
        doc = await self.coll.find_one(
            {"user_id": user_id, "graph": graph}, sort=[("started_at", -1)]
        )
        return self._load(doc)

    async def list_recent(self, graph: str | None = None, limit: int = 20) -> list[AgentRun]:
        query: dict[str, Any] = {"graph": graph} if graph else {}
        docs = await self.coll.find(query).sort("started_at", -1).limit(limit).to_list()
        return [AgentRun.model_validate(d) for d in docs]

    async def thread_ids_for_user(self, user_id: ObjectId) -> list[str]:
        return [
            str(d["thread_id"])
            async for d in self.coll.find({"user_id": user_id}, {"thread_id": 1})
        ]

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})
