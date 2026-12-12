"""Declarative index list, applied idempotently at startup and in test setup."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

import structlog
from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.errors import OperationFailure
from pymongo.operations import SearchIndexModel

from app.config import Settings
from app.db.client import Db

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class IndexSpec:
    collection: str
    keys: list[tuple[str, int]]
    options: dict[str, Any] = field(default_factory=dict)

    def model(self) -> IndexModel:
        return IndexModel(self.keys, **self.options)


A, D = ASCENDING, DESCENDING

INDEXES: list[IndexSpec] = [
    IndexSpec("rate_limits", [("expires_at", A)], {"expireAfterSeconds": 0, "name": "ttl"}),
    IndexSpec("rate_limits", [("user_id", A)], {"name": "user_id", "sparse": True}),
    IndexSpec("users", [("email", A)], {"unique": True, "name": "email_unique"}),
    IndexSpec("users", [("agent.status", A), ("agent.next_run_at", A)], {"name": "digest_due"}),
    IndexSpec("sessions", [("token_hash", A)], {"unique": True, "name": "token_hash_unique"}),
    IndexSpec("sessions", [("user_id", A)], {"name": "user_id"}),
    IndexSpec("sessions", [("expires_at", A)], {"expireAfterSeconds": 0, "name": "ttl"}),
    IndexSpec("login_codes", [("email", A)], {"name": "email"}),
    IndexSpec("login_codes", [("expires_at", A)], {"expireAfterSeconds": 0, "name": "ttl"}),
    IndexSpec("login_requests", [("email", A), ("created_at", A)], {"name": "email_created"}),
    IndexSpec("login_requests", [("ip", A), ("created_at", A)], {"name": "ip_created"}),
    IndexSpec("login_requests", [("created_at", A)], {"expireAfterSeconds": 86400, "name": "ttl"}),
    IndexSpec("documents", [("user_id", A), ("kind", A)], {"name": "user_kind"}),
    IndexSpec("profiles", [("user_id", A)], {"unique": True, "name": "user_unique"}),
    IndexSpec(
        "profile_versions",
        [("user_id", A), ("version", A)],
        {"unique": True, "name": "user_version"},
    ),
    IndexSpec("preferences", [("user_id", A)], {"unique": True, "name": "user_unique"}),
    IndexSpec(
        "jobs", [("source", A), ("source_job_id", A)], {"unique": True, "name": "source_job_unique"}
    ),
    IndexSpec("jobs", [("fingerprint", A)], {"name": "fingerprint"}),
    IndexSpec("jobs", [("content_hash", A)], {"name": "content_hash"}),
    IndexSpec("jobs", [("posted_at", D)], {"name": "posted_at"}),
    IndexSpec("jobs", [("status", A)], {"name": "status"}),
    IndexSpec("jobs", [("title_normalized", A)], {"name": "title_normalized"}),
    IndexSpec("jobs", [("submitted_by", A)], {"name": "submitted_by", "sparse": True}),
    IndexSpec(
        "company_boards",
        [("provider", A), ("board_token", A)],
        {"unique": True, "name": "provider_board_unique"},
    ),
    IndexSpec("matches", [("user_id", A), ("job_id", A)], {"unique": True, "name": "user_job"}),
    IndexSpec(
        "matches", [("user_id", A), ("status", A), ("score", D)], {"name": "user_status_score"}
    ),
    IndexSpec("matches", [("user_id", A), ("created_at", D)], {"name": "user_created"}),
    IndexSpec(
        "tailored_resumes",
        [("user_id", A), ("match_id", A)],
        {"unique": True, "name": "user_match"},
    ),
    IndexSpec(
        "outreach_drafts",
        [("user_id", A), ("match_id", A)],
        {"unique": True, "name": "user_match"},
    ),
    IndexSpec("feedback", [("user_id", A), ("match_id", A)], {"name": "user_match"}),
    IndexSpec("scoring_profiles", [("user_id", A)], {"name": "user_unique", "unique": True}),
    IndexSpec(
        "skill_insights",
        [("user_id", A), ("week_start", A)],
        {"name": "user_week_unique", "unique": True},
    ),
    IndexSpec(
        "suggestions",
        [("user_id", A), ("kind", A), ("key", A)],
        {"name": "user_kind_key_unique", "unique": True},
    ),
    IndexSpec(
        "feedback",
        [("user_id", A), ("match_id", A), ("kind", A)],
        {"unique": True, "name": "user_match_kind"},
    ),
    IndexSpec(
        "digests", [("user_id", A), ("digest_date", A)], {"unique": True, "name": "user_date"}
    ),
    IndexSpec(
        "agent_runs", [("user_id", A), ("graph", A), ("started_at", D)], {"name": "user_graph"}
    ),
    IndexSpec("llm_usage", [("user_id", A), ("created_at", A)], {"name": "user_created"}),
]


async def apply_indexes(db: Db) -> None:
    by_collection: dict[str, list[IndexModel]] = {}
    for spec in INDEXES:
        by_collection.setdefault(spec.collection, []).append(spec.model())
    for name, models in by_collection.items():
        await db[name].create_indexes(models)
    log.info("db.indexes_applied", collections=len(by_collection))


JOBS_VECTOR_INDEX = "jobs_embedding"


def vector_index_definition(settings: Settings) -> dict[str, Any]:
    return {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": settings.embedding_dimensions,
                "similarity": "cosine",
            },
            {"type": "filter", "path": "status"},
            {"type": "filter", "path": "posted_at"},
            {"type": "filter", "path": "work_mode"},
            {"type": "filter", "path": "duplicate_of"},
        ]
    }


async def apply_vector_indexes(db: Db, settings: Settings, max_wait: float = 180) -> None:
    """Create Atlas vector search indexes (Atlas / Atlas Local only). Idempotent.

    Atlas Local's search service can start after mongod, so listing is retried for a while.
    """
    coll = db["jobs"]
    if "jobs" not in await db.list_collection_names():
        await db.create_collection("jobs")
    # Both listing and creating can fail with "Error connecting to Search Index Management
    # service" while a fresh Atlas Local warms up, so the whole step is retried.
    async with asyncio.timeout(max_wait):
        while True:
            try:
                existing = [ix["name"] async for ix in await coll.list_search_indexes()]
                if JOBS_VECTOR_INDEX not in existing:
                    await coll.create_search_index(
                        SearchIndexModel(
                            definition=vector_index_definition(settings),
                            name=JOBS_VECTOR_INDEX,
                            type="vectorSearch",
                        )
                    )
                    log.info("db.vector_index_created", name=JOBS_VECTOR_INDEX)
                return
            except OperationFailure as exc:
                if "already exists" in str(exc).lower():
                    return
                log.info("db.search_service_waiting", error=str(exc)[:120])
                await asyncio.sleep(2)
