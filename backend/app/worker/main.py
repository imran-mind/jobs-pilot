"""Scheduler process: job ingestion every 2 h (S35) and the per-minute digest tick (S48).

APScheduler AsyncIOScheduler with a MongoDB job store (sync client, as APScheduler requires).
A Mongo lease keeps a job single-instance even if two workers run.
"""

import asyncio
import signal
from datetime import timedelta
from typing import Any

import structlog
from apscheduler.jobstores.mongodb import MongoDBJobStore
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from pymongo import MongoClient

from app.agents.checkpointer import create_checkpointer
from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.config import Settings, get_settings
from app.core.clock import SystemClock
from app.core.logging import configure_logging
from app.core.tracing import observability_callbacks
from app.db.client import create_client, database
from app.db.indexes import apply_indexes
from app.db.repositories.llm_usage import LlmUsageRepository
from app.email.base import get_email_sender
from app.llm.usage import UsageCallbackHandler
from app.worker.jobs.digest import digest_tick
from app.worker.jobs.ingest import ingest_once
from app.worker.scheduling import DbDigestScheduler

log = structlog.get_logger(__name__)

_DEPS: Deps | None = None
_RUNNER: AgentRunner | None = None
_SCHEDULER: DbDigestScheduler | None = None


async def scheduled_ingest() -> None:
    """Module-level so the Mongo job store can reference it by name."""
    if _DEPS is None:  # pragma: no cover
        log.error("worker.not_initialised")
        return
    await ingest_once(_DEPS)


async def scheduled_digests() -> None:
    """Module-level so the Mongo job store can reference it by name."""
    if _RUNNER is None or _SCHEDULER is None:  # pragma: no cover
        log.error("worker.not_initialised")
        return
    await digest_tick(_RUNNER, _SCHEDULER)


def build_scheduler(settings: Settings, sync_client: MongoClient[Any] | None) -> AsyncIOScheduler:
    jobstores: dict[str, Any] = {}
    if sync_client is not None:
        jobstores["default"] = MongoDBJobStore(
            database=settings.mongodb_db, collection="scheduler_jobs", client=sync_client
        )
    scheduler = AsyncIOScheduler(
        jobstores=jobstores,
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 600},
        timezone="UTC",
    )
    first = SystemClock().now() + timedelta(seconds=5) if settings.ingest_on_start else None
    scheduler.add_job(
        "app.worker.main:scheduled_ingest",
        "interval",
        minutes=settings.ingest_interval_minutes,
        id="ingest",
        replace_existing=True,
        next_run_time=first,
    )
    scheduler.add_job(
        "app.worker.main:scheduled_digests",
        "interval",
        minutes=1,
        id="digest_tick",
        replace_existing=True,
    )
    return scheduler


async def run() -> None:
    global _DEPS, _RUNNER, _SCHEDULER
    settings = get_settings()
    configure_logging(settings)
    client = create_client(settings)
    db = database(client, settings.mongodb_db)
    await apply_indexes(db)
    _DEPS = Deps(db=db, settings=settings, clock=SystemClock(), email=get_email_sender(settings))
    _DEPS.callbacks.append(UsageCallbackHandler(LlmUsageRepository(db, _DEPS.clock), settings))
    _DEPS.callbacks.extend(observability_callbacks(settings))
    checkpointer, checkpoint_client = create_checkpointer(settings)
    _RUNNER = AgentRunner(_DEPS, checkpointer)
    _SCHEDULER = DbDigestScheduler(db, _DEPS.clock, settings)
    rescheduled = await _SCHEDULER.reschedule_all()
    log.info("worker.digests_rescheduled", users=rescheduled)
    sync_client: MongoClient[Any] = MongoClient(settings.mongodb_uri, tz_aware=True)
    scheduler = build_scheduler(settings, sync_client)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    scheduler.start()
    log.info("worker.started", env=settings.env, jobs=[j.id for j in scheduler.get_jobs()])
    try:
        await stop.wait()
    finally:
        scheduler.shutdown(wait=False)
        await _RUNNER.shutdown()
        checkpoint_client.close()
        sync_client.close()
        await client.close()
        log.info("worker.stopped")
