from datetime import timedelta

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.db.repositories.users import UserRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures
from app.worker.jobs.tick import tick_once
from app.worker.scheduling import DbDigestScheduler
from tests.integration.digest.test_digest_graph import active_ravi
from tests.integration.matching.conftest import RaviFactory

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


async def test_tick_sends_due_digest_once(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    runner = AgentRunner(pool_deps, InMemorySaver())
    outbox = pool_deps.email
    assert isinstance(outbox, FakeEmailSender)
    uid = await active_ravi(pool_deps, make_ravi, tailored_resumes_enabled=False)
    await DbDigestScheduler(pool_deps.db, pool_deps.clock, pool_deps.settings).schedule_user(uid)
    # Make the slot due, as if the scheduled tick fires a few minutes after it.
    users = UserRepository(pool_deps.db, pool_deps.clock)
    await users.set_fields(uid, {"agent.next_run_at": pool_deps.clock.now() - timedelta(minutes=7)})

    first = await tick_once(pool_deps, runner)
    assert first.digests == 1 and first.digests_failed == 0
    assert len(outbox.sent) == 1

    # The slot moved to the next day: a second tick right after does nothing.
    second = await tick_once(pool_deps, runner)
    assert second.digests == 0
    assert len(outbox.sent) == 1


async def test_tick_with_nothing_due_is_a_no_op(pool_deps: Deps) -> None:
    result = await tick_once(pool_deps, AgentRunner(pool_deps, InMemorySaver()))
    assert result.digests == 0 and result.digests_failed == 0
