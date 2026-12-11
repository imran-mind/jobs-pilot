"""Scheduled job ingestion (every `INGEST_INTERVAL_MINUTES`, default 2 h)."""

import structlog

from app.agents.deps import Deps
from app.models.agent_run import AgentRun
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
        return await run_ingest(deps, only=only)
    finally:
        await lease.release()
