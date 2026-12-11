import asyncio
from datetime import timedelta
from typing import Any

import pytest

from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.indexes import JOBS_VECTOR_INDEX, apply_vector_indexes
from app.db.repositories.company_boards import CompanyBoardRepository
from app.db.repositories.jobs import JobRepository
from app.llm.fakes import FakeEmbeddings
from app.models.job import JDAnalysis, NormalizedJob
from app.sources.normalize import finalize, parse_location
from tests.conftest import FIXED_NOW
from tests.integration.conftest import wait_for_search_index

pytestmark = pytest.mark.integration


def nj(sid: str = "1", **kw: Any) -> NormalizedJob:
    base: dict[str, Any] = {
        "source": "greenhouse",
        "source_job_id": sid,
        "url": f"https://x/{sid}",
        "apply_url": f"https://x/{sid}",
        "title": "Senior Backend Engineer",
        "title_normalized": "",
        "company": "Northwind Pay",
        "company_normalized": "",
        "locations": [parse_location("Bangalore")],
        "description_text": "Build the payment ledger in Java and Kafka.",
        "posted_at": FIXED_NOW - timedelta(days=1),
    }
    base.update(kw)
    return finalize(NormalizedJob.model_validate(base))


async def test_upsert_new_unchanged_changed(db: Db) -> None:
    clock = FixedClock(FIXED_NOW)
    repo = JobRepository(db, clock)
    job, outcome = await repo.upsert_from_source(nj())
    assert outcome == "new"
    assert job.first_seen_at == FIXED_NOW == job.last_seen_at and job.status == "active"

    clock.advance(hours=2)
    again, outcome = await repo.upsert_from_source(nj())
    assert outcome == "unchanged"
    assert again.last_seen_at == FIXED_NOW + timedelta(hours=2)
    assert again.first_seen_at == FIXED_NOW
    assert again.updated_at == job.updated_at  # no content write
    assert again.content_hash == job.content_hash

    await repo.set_analysis(job.oid, JDAnalysis(content_hash=job.content_hash))
    changed, outcome = await repo.upsert_from_source(
        nj(description_text="Build the payment ledger in Go.")
    )
    assert outcome == "updated"
    assert changed.content_hash != job.content_hash
    assert changed.analysis is not None  # kept, but now out of date
    assert [j.id for j in await repo.needing_analysis()] == [job.id]
    assert await repo.count() == 1


async def test_close_unseen_and_reopen_counts_repost(db: Db) -> None:
    clock = FixedClock(FIXED_NOW)
    repo = JobRepository(db, clock)
    job, _ = await repo.upsert_from_source(nj())
    clock.advance(days=8)
    assert await repo.close_unseen(clock.now() - timedelta(days=7)) == 1
    closed = await repo.get(job.oid)
    assert closed is not None and closed.status == "closed"
    reopened, _ = await repo.upsert_from_source(nj())
    assert reopened.status == "active" and reopened.repost_count == 1


async def test_vector_search_finds_nearest_with_filters(db: Db, test_settings: Settings) -> None:
    repo = JobRepository(db, FixedClock(FIXED_NOW))
    emb = FakeEmbeddings(dimensions=test_settings.embedding_dimensions)
    texts = {
        "1": "Senior Backend Engineer Java Kafka payments ledger",
        "2": "Senior Frontend Engineer React TypeScript design editor",
        "3": "Data Engineer Spark Airflow pipelines",
    }
    ids = {}
    for sid, text in texts.items():
        mode = "remote" if sid == "3" else "hybrid"
        job, _ = await repo.upsert_from_source(nj(sid, title=text, work_mode=mode))
        await repo.set_embedding(job.oid, await emb.aembed_query(text))
        ids[sid] = job.id
    await apply_vector_indexes(db, test_settings)
    await wait_for_search_index(db, "jobs", JOBS_VECTOR_INDEX)
    query = await emb.aembed_query("backend engineer java kafka")
    results: list[Any] = []
    for _ in range(30):  # the index catches up asynchronously
        results = await repo.vector_search(query, limit=3)
        if len(results) == 3:
            break
        await asyncio.sleep(1)
    assert results[0][0].id == ids["1"]
    assert "embedding" not in results[0][0].model_dump(exclude_none=True)
    remote = await repo.vector_search(query, filters={"work_mode": "remote"}, limit=3)
    assert [j.id for j, _ in remote] == [ids["3"]]


async def test_company_boards_registry(db: Db) -> None:
    repo = CompanyBoardRepository(db, FixedClock(FIXED_NOW))
    board, created = await repo.add("lever", "orbit", "Orbit Logistics", ["IN"])
    assert created
    _, created = await repo.add("lever", "orbit", "Orbit Logistics")
    assert not created
    assert await repo.set_enabled("lever", "orbit", False)
    assert await repo.list(enabled_only=True) == []
    await repo.record_poll(board.oid, "HTTP 404")
    got = await repo.get("lever", "orbit")
    assert got is not None and got.last_error == "HTTP 404" and got.last_polled_at is None
