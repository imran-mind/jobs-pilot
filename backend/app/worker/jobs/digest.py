"""Scheduled digests: every minute, claim users whose slot is due and run their digest."""

import structlog

from app.agents.digest.graph import start_digest
from app.agents.runner import AgentRunner
from app.models.agent_run import AgentRun
from app.worker.scheduling import DbDigestScheduler

log = structlog.get_logger(__name__)


async def digest_tick(runner: AgentRunner, scheduler: DbDigestScheduler) -> list[AgentRun]:
    """One pass. Runs are sequential: a personal tool has a handful of users, and the
    per-user lead time (45 min) leaves room."""
    await scheduler.resume_expired_pauses()
    runs: list[AgentRun] = []
    for due in await scheduler.claim_due():
        try:
            run = await start_digest(runner, due.user_id, due.digest_date, wait=True)
            run = await runner.wait(run.oid)
            runs.append(run)
            log.info(
                "digest.run_done",
                user_id=str(due.user_id),
                digest_date=due.digest_date,
                status=run.status,
                outcome=run.output_ref.get("status"),
            )
        except Exception as exc:  # one user's failure never stops the others
            log.error("digest.run_crashed", user_id=str(due.user_id), error=str(exc)[:300])
    return runs
