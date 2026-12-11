"""Shared job pool. Not user-scoped (jobs are public postings), except `submitted_by`."""

import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Literal

from bson import ObjectId

from app.db.indexes import JOBS_VECTOR_INDEX
from app.db.repositories.base import BaseRepository
from app.models.job import ANALYSIS_SCHEMA_VERSION, JDAnalysis, Job, NormalizedJob, Quality

UpsertOutcome = Literal["new", "updated", "unchanged"]


class JobRepository(BaseRepository[Job]):
    collection_name = "jobs"
    model = Job

    async def get(self, job_id: ObjectId) -> Job | None:
        return await self._find_one({"_id": job_id})

    async def new_since(self, since: datetime) -> list[ObjectId]:
        """Active jobs first seen at or after `since` (this ingestion's new jobs)."""
        cursor = self.coll.find({"first_seen_at": {"$gte": since}, "status": "active"}, {"_id": 1})
        return [ObjectId(str(d["_id"])) async for d in cursor]

    async def get_by_source(self, source: str, source_job_id: str) -> Job | None:
        return await self._find_one({"source": source, "source_job_id": source_job_id})

    async def upsert_from_source(self, job: NormalizedJob) -> tuple[Job, UpsertOutcome]:
        """Keyed by (source, source_job_id). Unchanged content only bumps `last_seen_at`."""
        now = self.clock.now()
        fields = job.model_dump()
        existing = await self.coll.find_one(
            {"source": job.source, "source_job_id": job.source_job_id},
            {"content_hash": 1, "status": 1},
        )
        if existing is None:
            doc = {
                **fields,
                "first_seen_at": now,
                "last_seen_at": now,
                "status": "active",
                "duplicate_of": None,
                "repost_count": 0,
                "quality": Quality().model_dump(),
                "analysis": None,
                "embedding": None,
                "created_at": now,
                "updated_at": now,
            }
            res = await self.coll.update_one(
                {"source": job.source, "source_job_id": job.source_job_id},
                {"$setOnInsert": doc},
                upsert=True,
            )
            if res.upserted_id is not None:
                doc["_id"] = res.upserted_id
                return Job.model_validate(doc), "new"
            existing = await self.coll.find_one(
                {"source": job.source, "source_job_id": job.source_job_id},
                {"content_hash": 1, "status": 1},
            )
            assert existing is not None
        job_id = existing["_id"]
        assert isinstance(job_id, ObjectId)
        # A closed job showing up again is a repost.
        reopened = existing.get("status") == "closed"
        reopen = {"status": "active", "closed_at": None} if reopened else {}
        inc = {"repost_count": 1} if reopened else None
        if existing.get("content_hash") == job.content_hash:
            updated = await self._update_raw(job_id, {"last_seen_at": now, **reopen}, inc=inc)
            return updated, "unchanged"
        changed = {**fields, "last_seen_at": now, "embedding": None, **reopen}
        updated = await self._update_raw(job_id, changed, touch=True, inc=inc)
        return updated, "updated"

    async def _update_raw(
        self,
        job_id: ObjectId,
        fields: Mapping[str, Any],
        *,
        touch: bool = False,
        inc: Mapping[str, int] | None = None,
    ) -> Job:
        update = dict(fields)
        if touch:
            update["updated_at"] = self.clock.now()
        ops: dict[str, Any] = {"$set": update}
        if inc:
            ops["$inc"] = dict(inc)
        doc = await self.coll.find_one_and_update({"_id": job_id}, ops, return_document=True)
        assert doc is not None
        return Job.model_validate(doc)

    async def set_fields(self, job_id: ObjectId, **fields: Any) -> None:
        await self.coll.update_one({"_id": job_id}, {"$set": fields})

    async def find_same_fingerprint(self, fingerprint: str, exclude: ObjectId) -> list[Job]:
        docs = await self.coll.find(
            {"fingerprint": fingerprint, "_id": {"$ne": exclude}}, {"embedding": 0}
        ).to_list()
        return [Job.model_validate(d) for d in docs]

    async def find_same_company(
        self, company_normalized: str, exclude: ObjectId, limit: int = 200
    ) -> list[Job]:
        docs = (
            await self.coll.find(
                {
                    "company_normalized": company_normalized,
                    "_id": {"$ne": exclude},
                    "duplicate_of": None,
                },
                {"embedding": 0},
            )
            .limit(limit)
            .to_list()
        )
        return [Job.model_validate(d) for d in docs]

    async def close_unseen(self, before: datetime) -> int:
        """Jobs not returned by their source since `before` are closed (never user-submitted)."""
        res = await self.coll.update_many(
            {
                "status": "active",
                "last_seen_at": {"$lt": before},
                "source": {"$ne": "user_submitted"},
            },
            {"$set": {"status": "closed", "closed_at": self.clock.now()}},
        )
        return res.modified_count

    async def needing_analysis(self, limit: int = 500) -> list[Job]:
        """Active canonical jobs with no analysis, a stale schema, or changed content."""
        query = {
            "status": "active",
            "duplicate_of": None,
            "quality.is_suspected_scam": {"$ne": True},
            "$or": [
                {"analysis": None},
                {"analysis.schema_version": {"$lt": ANALYSIS_SCHEMA_VERSION}},
                {"$expr": {"$ne": ["$analysis.content_hash", "$content_hash"]}},
            ],
        }
        docs = await self.coll.find(query, {"embedding": 0}).limit(limit).to_list()
        return [Job.model_validate(d) for d in docs]

    async def needing_embedding(self, limit: int = 500) -> list[Job]:
        docs = (
            await self.coll.find(
                {"status": "active", "analysis": {"$ne": None}, "embedding": None},
                {"embedding": 0},
            )
            .limit(limit)
            .to_list()
        )
        return [Job.model_validate(d) for d in docs]

    async def set_analysis(self, job_id: ObjectId, analysis: JDAnalysis) -> None:
        await self.coll.update_one(
            {"_id": job_id},
            {"$set": {"analysis": analysis.model_dump(), "embedding": None}},
        )

    async def set_embedding(self, job_id: ObjectId, vector: Sequence[float]) -> None:
        await self.coll.update_one({"_id": job_id}, {"$set": {"embedding": list(vector)}})

    async def vector_search(
        self,
        vector: Sequence[float],
        *,
        filters: Mapping[str, Any] | None = None,
        limit: int = 50,
        num_candidates: int | None = None,
    ) -> list[tuple[Job, float]]:
        """Nearest active canonical jobs by cosine similarity. `filters` may use the index's
        filter fields only: status, posted_at, work_mode, duplicate_of."""
        flt: dict[str, Any] = {"status": "active", "duplicate_of": None}
        flt.update(filters or {})
        pipeline: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": JOBS_VECTOR_INDEX,
                    "path": "embedding",
                    "queryVector": list(vector),
                    "numCandidates": num_candidates or max(limit * 10, 100),
                    "limit": limit,
                    "filter": flt,
                }
            },
            {"$addFields": {"_score": {"$meta": "vectorSearchScore"}}},
            {"$project": {"embedding": 0}},
        ]
        out: list[tuple[Job, float]] = []
        async for doc in await self.coll.aggregate(pipeline):
            raw_score = doc.pop("_score", 0.0)
            score = float(raw_score) if isinstance(raw_score, int | float) else 0.0
            out.append((Job.model_validate(doc), score))
        return out

    async def find_by_title_keys(
        self, keys: Sequence[str], posted_since: datetime, limit: int = 300
    ) -> list[Job]:
        """Active canonical recent jobs whose normalized title contains any of `keys`
        (already-normalized phrases). Includes embeddings for similarity."""
        patterns = [re.escape(k) for k in keys if k.strip()]
        if not patterns:
            return []
        docs = (
            await self.coll.find(
                {
                    "status": "active",
                    "duplicate_of": None,
                    "posted_at": {"$gte": posted_since},
                    "title_normalized": {"$regex": "|".join(patterns)},
                }
            )
            .sort("posted_at", -1)
            .limit(limit)
            .to_list()
        )
        return [Job.model_validate(d) for d in docs]

    async def get_many(self, job_ids: Sequence[ObjectId]) -> list[Job]:
        docs = await self.coll.find({"_id": {"$in": list(job_ids)}}).to_list()
        return [Job.model_validate(d) for d in docs]

    async def recent_analyzed(self, posted_since: datetime, limit: int = 2000) -> list[Job]:
        docs = (
            await self.coll.find(
                {
                    "status": "active",
                    "duplicate_of": None,
                    "analysis": {"$ne": None},
                    "posted_at": {"$gte": posted_since},
                }
            )
            .limit(limit)
            .to_list()
        )
        return [Job.model_validate(d) for d in docs]

    async def mark_aged_stale(self, posted_before: datetime, reason: str) -> int:
        res = await self.coll.update_many(
            {"status": "active", "posted_at": {"$lt": posted_before}, "quality.is_stale": False},
            {"$set": {"quality.is_stale": True}, "$addToSet": {"quality.reasons": reason}},
        )
        return res.modified_count

    async def count(self, query: Mapping[str, Any] | None = None) -> int:
        return await self.coll.count_documents(dict(query or {}))
