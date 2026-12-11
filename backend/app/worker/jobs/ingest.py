"""Scheduled job ingestion (every `INGEST_INTERVAL_MINUTES`, default 2 h), then instant alerts
for this run's new jobs (S70)."""

import structlog

from app.agents.deps import Deps
from app.db.repositories.jobs import JobRepository
from app.models.agent_run import AgentRun
from app.services.instant_alerts import send_instant_alerts
from app.services.job_pipeline import run_ingest
from app.worker.lock import Lease

log = structlog.get_logger(__name__)


async def ingest_once(deps: Deps, only: list[str] | None = None) -> AgentRun | None:
    """Runs ingestion under the `ingest` lease. Returns None if another worker holds it."""
    lease = Lease(deps.db, "ingest", deps.clock, deps.settings.worker_lock_ttl_seconds)
    if not await lease.acquire():
        log.info("ingest.skipped_locked")
        return None
    try:
        started = deps.clock.now()
        run = await run_ingest(deps, only=only)
        try:
            # S70: score this ingestion's new jobs for opted-in users and alert on the best.
            new_jobs = await JobRepository(deps.db, deps.clock).new_since(started)
            sent = await send_instant_alerts(deps, new_jobs)
            log.info("alerts.done", new_jobs=len(new_jobs), sent=sent)
        except Exception as exc:  # alerts never fail the ingestion
            log.error("alerts.failed", error=str(exc)[:300])
        return run
    finally:
        await lease.release()
