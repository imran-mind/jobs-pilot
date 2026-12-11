from typing import Any

import httpx
import pytest
import respx

from app.agents.deps import Deps
from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.company_boards import CompanyBoardRepository
from app.db.repositories.jobs import JobRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import FakeEmbeddings
from app.worker.jobs.ingest import ingest_once
from app.worker.lock import Lease
from tests.conftest import FIXED_NOW

pytestmark = pytest.mark.integration


def make_deps(db: Db, settings: Settings, **overrides: Any) -> Deps:
    s = settings.model_copy(update={"job_sources": ["fixtures", "lever"], **overrides})
    return Deps(
        db=db,
        settings=s,
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
        embeddings=FakeEmbeddings(s.embedding_dimensions),
    )


@respx.mock
async def test_ingest_populates_jobs_and_records_failing_source(
    db: Db, test_settings: Settings
) -> None:
    deps = make_deps(db, test_settings)
    boards = CompanyBoardRepository(db, deps.clock)
    await boards.add("lever", "gone", "Gone Inc")
    respx.get("https://api.lever.co/v0/postings/gone").mock(return_value=httpx.Response(404))

    run = await ingest_once(deps)

    assert run is not None and run.status == "succeeded", run
    s = run.stats
    assert (s["fetched"], s["new"], s["duplicates"]) == (12, 12, 1)
    assert s["sources"]["fixtures"]["suspected_scams"] == 1
    assert s["failed_sources"] == ["lever:gone"]
    assert "HTTP 404" in s["sources"]["lever:gone"]["errors"][0]
    assert (s["analyzed"], s["failed"], s["embedded"]) == (10, 0, 10)
    gone = await boards.get("lever", "gone")
    assert gone is not None and gone.last_error and "404" in gone.last_error

    repo = JobRepository(db, deps.clock)
    canonical = await repo.get_by_source("fixtures", "fx-1001")
    dup = await repo.get_by_source("adzuna", "fx-2001")
    assert canonical is not None and dup is not None
    assert dup.duplicate_of == canonical.id and canonical.duplicate_of is None
    assert canonical.analysis is not None
    assert [x.canonical for x in canonical.analysis.must_have_skills] == [
        "java",
        "spring boot",
        "kafka",
        "postgresql",
    ]
    assert canonical.embedding is not None and len(canonical.embedding) == 64
    stale = await repo.get_by_source("fixtures", "fx-3002")
    assert stale is not None and stale.quality.is_stale
    scam = await repo.get_by_source("fixtures", "fx-3001")
    assert scam is not None and scam.quality.is_suspected_scam and scam.analysis is None

    stored = await AgentRunRepository(db, deps.clock).list_recent("job_ingestion")
    assert stored[0].id == run.id

    # Second run: nothing new, nothing re-analyzed.
    again = await ingest_once(deps)
    assert again is not None
    assert (again.stats["new"], again.stats["unchanged"], again.stats["analyzed"]) == (0, 12, 0)


async def test_lock_prevents_concurrent_runs(db: Db, test_settings: Settings) -> None:
    deps = make_deps(db, test_settings, job_sources=["fixtures"])
    holder = Lease(db, "ingest", deps.clock)
    assert await holder.acquire()
    assert await ingest_once(deps) is None
    assert await JobRepository(db, deps.clock).count() == 0
    await holder.release()
    run = await ingest_once(deps)
    assert run is not None and run.status == "succeeded"


async def test_expired_lease_can_be_taken_over(db: Db) -> None:
    clock = FixedClock(FIXED_NOW)
    a = Lease(db, "x", clock, ttl_seconds=60)
    b = Lease(db, "x", clock, ttl_seconds=60)
    assert await a.acquire()
    assert not await b.acquire()
    clock.advance(seconds=61)
    assert await b.acquire()
    await a.release()  # not the owner any more: no effect
    assert not await Lease(db, "x", clock).acquire()
