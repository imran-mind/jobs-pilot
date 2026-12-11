import io
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from bson import ObjectId
from docx import Document
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.agents.tailoring.nodes import resume_files
from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import FakeEmbeddings, clear_fixtures, register_fixture
from tests.conftest import FIXED_NOW
from tests.integration.tailoring.conftest import seed_match

pytestmark = pytest.mark.integration

FAITHFUL = json.loads(Path("tests/fixtures/llm/tailoring.rewrite/default.json").read_text())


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


async def run(runner: AgentRunner, uid: ObjectId, mid: ObjectId) -> Any:
    return await runner.run_to_completion(
        "tailoring", {"user_id": str(uid), "match_id": str(mid)}, uid
    )


async def test_happy_path_ready_with_files(runner: AgentRunner, db: Db) -> None:
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    result = await run(runner, uid, mid)
    assert result.status == "succeeded", result.error
    assert result.stats["status"] == "ready" and result.stats["attempts"] == 1
    doc = await TailoredResumeRepository(db).get_for_match(uid, mid)
    assert doc is not None and doc.status == "ready"
    assert doc.grounding.passed and doc.content is not None
    assert doc.content.experiences[0].title == "SDE III"
    assert any(c.source == "Razorpay role" for c in doc.changes)
    assert doc.files.pdf_gridfs_id and doc.files.docx_gridfs_id
    pdf = await resume_files(runner.deps).get(doc.files.pdf_gridfs_id)
    assert pdf.startswith(b"%PDF")


async def test_always_fabricating_rewrite_falls_back_after_two_attempts(
    runner: AgentRunner, db: Db
) -> None:
    fabricated = json.loads(json.dumps(FAITHFUL))
    fabricated["experiences"][0]["bullets"][0]["text"] = (
        "Built idempotent Kafka consumers in Rust, cutting duplicate refunds by 45%"
    )
    calls: list[int] = []

    def rewrite(_: Any) -> dict[str, Any]:
        calls.append(1)
        return fabricated

    register_fixture("tailoring.rewrite", rewrite)
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    result = await run(runner, uid, mid)
    assert result.status == "succeeded", result.error
    assert len(calls) == 2
    doc = await TailoredResumeRepository(db).get_for_match(uid, mid)
    assert doc is not None and doc.status == "fallback"
    assert not doc.grounding.passed and doc.grounding.attempts == 2
    assert doc.grounding.issues  # why it fell back
    assert doc.content is not None
    texts = [b.text for e in doc.content.experiences for b in e.bullets]
    assert not any("Rust" in t or "45%" in t for t in texts)  # never the fabricated version
    assert (
        "Built idempotent payment-status consumers on Kafka, cutting duplicate refunds by 38%"
        in texts
    )
    docx = await resume_files(runner.deps).get(doc.files.docx_gridfs_id)  # type: ignore[arg-type]
    body = "\n".join(p.text for p in Document(io.BytesIO(docx)).paragraphs)
    assert "Rust" not in body and "45%" not in body


async def test_second_attempt_fixes_issues(runner: AgentRunner, db: Db) -> None:
    bad = json.loads(json.dumps(FAITHFUL))
    bad["skills"].insert(0, "Rust")
    register_fixture("tailoring.rewrite", bad, once=True)
    register_fixture("tailoring.rewrite", FAITHFUL)
    uid = ObjectId()
    mid = await seed_match(db, runner.deps.clock, uid)
    result = await run(runner, uid, mid)
    assert result.stats == {
        "attempts": 2,
        "status": "ready",
        "changes": result.stats["changes"],
        "last_issues": 0,
    }


# ---------------------------------------------------------------- API


def runner_of(client: httpx.AsyncClient) -> AgentRunner:
    r: AgentRunner = client.app.state.runner  # type: ignore[attr-defined]
    return r


async def test_api_generate_idempotent_and_download(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    mid = await seed_match(db, clock, ObjectId(ravi))
    url = f"/api/v1/matches/{mid}/tailored-resume"
    assert (await app_client.get(url)).status_code == 404

    r = await app_client.post(url)
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    assert r.json()["status"] == "pending"
    again = await app_client.post(url)  # in progress: not started twice
    assert again.status_code == 200 and again.json()["run_id"] == run_id
    await runner_of(app_client).wait(run_id)

    body = (await app_client.get(url)).json()
    assert body["status"] == "ready" and body["grounding"] == {"passed": True, "attempts": 1}
    assert body["formats"] == ["pdf", "docx"]
    assert all({"what", "source"} <= c.keys() for c in body["changes"])
    ready = await app_client.post(url)
    assert ready.status_code == 200 and ready.json()["run_id"] == run_id

    pdf = await app_client.get(f"{url}/file", params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf.headers["content-disposition"]
    docx = await app_client.get(f"{url}/file", params={"format": "docx"})
    assert docx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml"
    )
    assert docx.content[:2] == b"PK"
    bad = await app_client.get(f"{url}/file", params={"format": "txt"})
    assert bad.status_code == 422


async def test_api_requires_auth_and_isolates_users(
    app_client: httpx.AsyncClient,
    ravi: str,
    other_client: httpx.AsyncClient,
    db: Db,
    clock: FixedClock,
) -> None:
    mid = await seed_match(db, clock, ObjectId(ravi))
    url = f"/api/v1/matches/{mid}/tailored-resume"
    r = await app_client.post(url)
    await runner_of(app_client).wait(r.json()["run_id"])
    for method in ("get", "post"):
        resp = await getattr(other_client, method)(url)
        assert resp.status_code == 404
    assert (await other_client.get(f"{url}/file")).status_code == 404
    assert (await app_client.get("/api/v1/matches/not-an-id/tailored-resume")).status_code == 404
    async with httpx.AsyncClient(
        transport=app_client._transport, base_url="http://testserver"
    ) as anon:
        assert (await anon.get(url)).status_code == 401
