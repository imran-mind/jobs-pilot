"""Job ingestion pipeline (docs/job-sources.md → "Ingestion pipeline").

fetch → normalize → upsert → dedupe → quality → close unseen → analysis → embeddings.
One failing source never stops the others. Used by the worker and `app.cli run-ingest`.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import httpx
import structlog

from app.agents.deps import Deps
from app.agents.job_analysis.graph import build_graph as build_analysis_graph
from app.agents.job_analysis.nodes import initial_state, is_current
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.company_boards import CompanyBoardRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.users import UserRepository
from app.models.agent_run import AgentRun
from app.models.job import CompanyBoard, Job
from app.services import quality
from app.services.dedupe import apply_dedupe
from app.sources.adzuna import AdzunaSource, build_queries
from app.sources.ashby import AshbySource
from app.sources.base import JobSource, SourceHttp, make_http_client
from app.sources.fixtures import FixtureSource
from app.sources.greenhouse import GreenhouseSource
from app.sources.lever import LeverSource

log = structlog.get_logger(__name__)

BOARD_SOURCES: dict[str, Callable[[SourceHttp, CompanyBoard], JobSource]] = {
    "greenhouse": GreenhouseSource,
    "lever": LeverSource,
    "ashby": AshbySource,
}
EMBED_BATCH = 64


@dataclass
class SourceStats:
    fetched: int = 0
    new: int = 0
    updated: int = 0
    unchanged: int = 0
    duplicates: int = 0
    reposts: int = 0
    suspected_scams: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class PlannedSource:
    """A source plus the board row it polls (for last_polled_at / last_error)."""

    source: JobSource
    key: str
    board: CompanyBoard | None = None


def embedding_text(job: Job) -> str:
    """Title + must-haves + responsibilities, not the whole JD (cheaper, less noise)."""
    parts = [job.title]
    if job.analysis:
        must = ", ".join(s.name for s in job.analysis.must_have_skills)
        if must:
            parts.append(f"Must have: {must}")
        nice = ", ".join(s.name for s in job.analysis.nice_to_have_skills)
        if nice:
            parts.append(f"Nice to have: {nice}")
        parts.extend(job.analysis.responsibilities)
    return "\n".join(parts)


async def plan_sources(
    deps: Deps, client: httpx.AsyncClient, only: Sequence[str] | None = None
) -> tuple[list[PlannedSource], list[str]]:
    """Sources to run from settings.job_sources (optionally narrowed). Returns (planned, notes)."""
    settings = deps.settings
    names = [n for n in settings.job_sources if not only or n in only]
    planned: list[PlannedSource] = []
    notes: list[str] = []
    boards = CompanyBoardRepository(deps.db, deps.clock)
    for name in names:
        if name == "fixtures":
            planned.append(PlannedSource(FixtureSource(deps.clock), "fixtures"))
        elif name == "adzuna":
            if not (settings.adzuna_app_id and settings.adzuna_app_key):
                notes.append("adzuna: not configured (ADZUNA_APP_ID / ADZUNA_APP_KEY)")
                continue
            users = await UserRepository(deps.db, deps.clock).active_users()
            prefs = await PreferencesRepository(deps.db, deps.clock).for_users(
                [u.oid for u in users]
            )
            queries = build_queries(
                [t for p in prefs for t in p.target_titles],
                [loc.model_dump() for p in prefs for loc in p.locations],
                settings.adzuna_countries,
            )
            if not queries:
                notes.append("adzuna: no active users with titles and locations")
                continue
            planned.append(
                PlannedSource(
                    AdzunaSource(
                        SourceHttp(client, per_second=1.0),
                        settings.adzuna_app_id,
                        settings.adzuna_app_key.get_secret_value(),
                        queries,
                        daily_budget=settings.adzuna_daily_budget,
                    ),
                    "adzuna",
                )
            )
        elif name in BOARD_SOURCES:
            http = SourceHttp(client, per_second=4.0)
            for board in await boards.list(enabled_only=True):
                if board.provider == name:
                    planned.append(
                        PlannedSource(
                            BOARD_SOURCES[name](http, board),
                            f"{name}:{board.board_token}",
                            board,
                        )
                    )
        else:
            notes.append(f"{name}: unknown source")
    return planned, notes


async def ingest_source(deps: Deps, planned: PlannedSource, stats: SourceStats) -> None:
    repo = JobRepository(deps.db, deps.clock)
    now = deps.clock.now()
    src = planned.source
    async for raw in src.fetch(None):
        stats.fetched += 1
        try:
            normalized = src.normalize(raw)
        except Exception as exc:  # one bad payload must not stop the source
            stats.errors.append(f"normalize: {exc.__class__.__name__}")
            continue
        if not normalized.source_job_id or not normalized.title:
            continue
        job, outcome = await repo.upsert_from_source(normalized)
        setattr(stats, outcome, getattr(stats, outcome) + 1)
        if outcome == "unchanged":
            continue
        dedupe = await apply_dedupe(repo, job)
        if dedupe == "duplicate":
            stats.duplicates += 1
        elif dedupe == "repost":
            stats.reposts += 1
        fresh = await repo.get(job.oid)
        assert fresh is not None
        q = quality.assess(fresh, now, deps.settings.job_stale_after_days)
        if q.is_suspected_scam:
            stats.suspected_scams += 1
        await repo.set_fields(job.oid, quality=q.model_dump())


async def analyze_jobs(deps: Deps, jobs: list[Job]) -> dict[str, int]:
    """Run the job analysis graph for each job with bounded concurrency."""
    graph = build_analysis_graph(deps)
    sem = asyncio.Semaphore(max(1, deps.settings.analysis_concurrency))
    counts = {"analyzed": 0, "skipped": 0, "failed": 0}

    async def one(job: Job) -> None:
        if is_current(job):
            counts["skipped"] += 1
            return
        async with sem:
            try:
                await graph.ainvoke(
                    initial_state(job),
                    config={"metadata": {"graph": "job_analysis", "job_id": job.id_str}},
                )
                counts["analyzed"] += 1
            except Exception as exc:
                counts["failed"] += 1
                log.warning("job_analysis.failed", job_id=job.id_str, error=str(exc)[:200])

    await asyncio.gather(*(one(j) for j in jobs))
    return counts


async def embed_jobs(deps: Deps, jobs: list[Job]) -> int:
    repo = JobRepository(deps.db, deps.clock)
    done = 0
    for i in range(0, len(jobs), EMBED_BATCH):
        batch = jobs[i : i + EMBED_BATCH]
        vectors = await deps.embeddings.aembed_documents([embedding_text(j) for j in batch])
        for job, vec in zip(batch, vectors, strict=True):
            await repo.set_embedding(job.oid, vec)
            done += 1
    return done


async def run_ingest(
    deps: Deps,
    *,
    only: Sequence[str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> AgentRun:
    """One full ingestion run, recorded as an `agent_runs` row (graph=job_ingestion)."""
    runs = AgentRunRepository(deps.db, deps.clock)
    now = deps.clock.now()
    run = await runs.create(
        AgentRun(graph="job_ingestion", status="running", started_at=now, step="fetch")
    )
    own_client = client is None
    http = client or make_http_client()
    per_source: dict[str, dict[str, Any]] = {}
    try:
        planned, notes = await plan_sources(deps, http, only)
        boards = CompanyBoardRepository(deps.db, deps.clock)
        for p in planned:
            stats = SourceStats()
            try:
                await ingest_source(deps, p, stats)
                if p.board:
                    await boards.record_poll(p.board.oid, None)
            except Exception as exc:
                msg = f"{exc.__class__.__name__}: {str(exc)[:200]}"
                stats.errors.append(msg)
                log.warning("ingest.source_failed", source=p.key, error=msg)
                if p.board:
                    await boards.record_poll(p.board.oid, msg)
            per_source[p.key] = stats.__dict__
        jobs = JobRepository(deps.db, deps.clock)
        await runs.update(run.oid, step="quality")
        closed = await jobs.close_unseen(now - timedelta(days=deps.settings.job_close_after_days))
        aged = await jobs.mark_aged_stale(
            now - timedelta(days=deps.settings.job_stale_after_days),
            f"posted more than {deps.settings.job_stale_after_days} days ago",
        )
        await runs.update(run.oid, step="analysis")
        analysis = await analyze_jobs(deps, await jobs.needing_analysis())
        await runs.update(run.oid, step="embeddings")
        embedded = await embed_jobs(deps, await jobs.needing_embedding())
        totals = {
            k: sum(int(s[k]) for s in per_source.values())
            for k in ("fetched", "new", "updated", "unchanged", "duplicates", "reposts")
        }
        failed_sources = [k for k, s in per_source.items() if s["errors"]]
        stats_out = {
            **totals,
            "closed": closed,
            "marked_stale": aged,
            **analysis,
            "embedded": embedded,
            "sources": per_source,
            "failed_sources": failed_sources,
            "notes": notes,
        }
        updated = await runs.update(
            run.oid,
            status="succeeded",
            step=None,
            finished_at=deps.clock.now(),
            stats=stats_out,
        )
        log.info("ingest.done", **{k: v for k, v in stats_out.items() if k != "sources"})
        return updated or run
    except Exception as exc:
        log.exception("ingest.failed")
        failed = await runs.update(
            run.oid,
            status="failed",
            finished_at=deps.clock.now(),
            error=f"{exc.__class__.__name__}: {str(exc)[:300]}",
            stats={"sources": per_source},
        )
        return failed or run
    finally:
        if own_client:
            await http.aclose()
