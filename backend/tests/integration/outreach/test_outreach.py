import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from bson import ObjectId
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.outreach import OutreachRepository
from app.db.repositories.preferences import PreferencesRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import FakeEmbeddings, clear_fixtures, register_fixture
from app.models.preferences import PreferencesContent
from tests.conftest import FIXED_NOW
from tests.integration.tailoring.conftest import seed_match

pytestmark = pytest.mark.integration

GROUNDED = json.loads(Path("tests/fixtures/llm/outreach.draft/default.json").read_text())


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


@pytest.fixture
def runner(db: Db, test_settings: Settings) -> AgentRunner:
    deps = Deps(
        db=db,
        settings=test_settings,
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
        embeddings=FakeEmbeddings(test_settings.embedding_dimensions),
    )
    return AgentRunner(deps, InMemorySaver())


def fabricated() -> dict[str, Any]:
    bad = json.loads(json.dumps(GROUNDED))
    bad["cover_letter"][1]["sentences"][0]["text"] = (
        "At Flipkart I led a team of 40 engineers building payments in Rust."
    )
    return bad


async def run(runner: AgentRunner, uid: ObjectId, mid: ObjectId) -> Any:
    return await runner.run_to_completion(
        "outreach", {"user_id": str(uid), "match_id": str(mid)}, uid
    )


async def test_graph_drafts_grounded_letter_and_short_message(runner: AgentRunner, db: Db) -> None:
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    result = await run(runner, uid, mid)
    assert result.status == "succeeded", result.error
    doc = await OutreachRepository(db).get_for_match(uid, mid)
    assert doc is not None and doc.status == "ready" and doc.attempts == 1
    assert doc.cover_letter is not None and doc.linkedin_message is not None
    assert doc.cover_letter.startswith("Dear Northwind Pay hiring team,")
    assert doc.cover_letter.rstrip().endswith("Ravi Menon")
    assert "38%" in doc.cover_letter
    assert len(doc.linkedin_message) <= 300


async def test_fabricating_draft_is_never_shown(runner: AgentRunner, db: Db) -> None:
    calls: list[int] = []

    def draft(_: Any) -> dict[str, Any]:
        calls.append(1)
        return fabricated()

    register_fixture("outreach.draft", draft)
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    result = await run(runner, uid, mid)
    assert result.status == "succeeded", result.error
    assert len(calls) == 2
    doc = await OutreachRepository(db).get_for_match(uid, mid)
    assert doc is not None and doc.status == "failed"
    assert doc.cover_letter is None and doc.linkedin_message is None and doc.content is None
    assert doc.error


async def test_second_attempt_fixes_issues(runner: AgentRunner, db: Db) -> None:
    register_fixture("outreach.draft", fabricated(), once=True)
    register_fixture("outreach.draft", GROUNDED)
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    await run(runner, uid, mid)
    doc = await OutreachRepository(db).get_for_match(uid, mid)
    assert doc is not None and doc.status == "ready" and doc.attempts == 2
    assert doc.cover_letter is not None and "Rust" not in doc.cover_letter


def runner_of(client: httpx.AsyncClient) -> AgentRunner:
    r: AgentRunner = client.app.state.runner  # type: ignore[attr-defined]
    return r


async def enable(db: Db, clock: FixedClock, uid: ObjectId, on: bool = True) -> None:
    await PreferencesRepository(db, clock).upsert(
        uid, PreferencesContent(outreach_drafts_enabled=on)
    )


async def test_api_disabled_then_generate_idempotent(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    mid = await seed_match(db, clock, ObjectId(ravi))
    url = f"/api/v1/matches/{mid}/outreach"
    assert (await app_client.get(url)).status_code == 404

    off = await app_client.post(url)
    assert off.status_code == 409 and off.json()["error"]["code"] == "outreach_disabled"

    await enable(db, clock, ObjectId(ravi))
    r = await app_client.post(url)
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    again = await app_client.post(url)  # in progress: not started twice
    assert again.status_code == 200 and again.json()["run_id"] == run_id
    await runner_of(app_client).wait(run_id)

    body = (await app_client.get(url)).json()
    assert body["status"] == "ready"
    assert body["cover_letter"].startswith("Dear Northwind Pay hiring team,")
    assert body["message_chars"] == len(body["linkedin_message"]) <= 300
    assert all(s["source_ids"] for s in body["sources"])
    ready = await app_client.post(url)
    assert ready.status_code == 200 and ready.json()["run_id"] == run_id


async def test_api_failed_draft_has_no_text_and_isolates_users(
    app_client: httpx.AsyncClient,
    ravi: str,
    other_client: httpx.AsyncClient,
    db: Db,
    clock: FixedClock,
) -> None:
    register_fixture("outreach.draft", fabricated())
    mid = await seed_match(db, clock, ObjectId(ravi))
    await enable(db, clock, ObjectId(ravi))
    url = f"/api/v1/matches/{mid}/outreach"
    r = await app_client.post(url)
    await runner_of(app_client).wait(r.json()["run_id"])
    body = (await app_client.get(url)).json()
    assert body["status"] == "failed"
    assert body["cover_letter"] is None and body["linkedin_message"] is None
    assert body["sources"] == []
    # A failed draft can be retried.
    clear_fixtures()
    retry = await app_client.post(url)
    assert retry.status_code == 202
    await runner_of(app_client).wait(retry.json()["run_id"])
    assert (await app_client.get(url)).json()["status"] == "ready"

    for method in ("get", "post"):
        assert (await getattr(other_client, method)(url)).status_code == 404
    async with httpx.AsyncClient(
        transport=app_client._transport, base_url="http://testserver"
    ) as anon:
        assert (await anon.get(url)).status_code == 401
