"""One scheduler pass without the long-running worker.

For hosts that trigger work on a schedule instead of keeping a process alive (Cloud Run job
+ Cloud Scheduler on the GCP free tier, see docs/deployment.md). Runs the same passes the
worker runs every minute / hour: due digests, then weekly skill insights. Both are
idempotent and claim work atomically, so overlapping ticks or a running worker are safe.
"""

from dataclasses import dataclass

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.services.skill_insights import insights_tick
from app.worker.jobs.digest import digest_tick
from app.worker.scheduling import DbDigestScheduler


@dataclass(frozen=True)
class TickResult:
    digests: int
    digests_failed: int
    insights: int


async def tick_once(deps: Deps, runner: AgentRunner) -> TickResult:
    scheduler = DbDigestScheduler(deps.db, deps.clock, deps.settings)
    runs = await digest_tick(runner, scheduler)
    insights = await insights_tick(deps.db, deps.clock)
    return TickResult(
        digests=len(runs),
        digests_failed=sum(r.status != "succeeded" for r in runs),
        insights=insights,
    )
