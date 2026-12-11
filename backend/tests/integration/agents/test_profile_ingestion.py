import httpx
import pytest
from bson import ObjectId

from app.agents.runner import AgentRunner
from tests.integration.api.test_documents import upload

pytestmark = pytest.mark.integration


def runner_of(client: httpx.AsyncClient) -> AgentRunner:
    r: AgentRunner = client.app.state.runner  # type: ignore[attr-defined]
    return r


async def build(client: httpx.AsyncClient) -> dict:  # type: ignore[type-arg]
    r = await client.post("/api/v1/profile/build")
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    await runner_of(client).wait(run_id)
    return (await client.get(f"/api/v1/agent-runs/{run_id}")).json()  # type: ignore[no-any-return]


async def test_ravi_documents_need_input_then_resolve_saves_version_1(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    await upload(app_client, "ravi_resume.pdf")
    await upload(app_client, "ravi_linkedin.pdf", "linkedin_pdf")
    run = await build(app_client)
    assert run["status"] == "needs_input", run
    conflicts = run["needs_input"]["conflicts"]
    assert len(conflicts) == 1 and conflicts[0]["field"] == "experiences.exp_1.title"

    draft = (await app_client.get("/api/v1/profile")).json()
    assert draft["status"] == "draft" and draft["pending_run_id"] == run["id"]
    docs = (await app_client.get("/api/v1/documents")).json()
    resume = next(d for d in docs if d["kind"] == "resume")
    assert resume["parse_status"] == "parsed" and resume["parse_summary"]["roles"] == 3

    r = await app_client.post(
        "/api/v1/profile/conflicts/resolve",
        json={
            "resolutions": [
                {"conflict_id": conflicts[0]["id"], "value": "Senior Software Engineer"}
            ]
        },
    )
    assert r.status_code == 200 and r.json()["run_id"] == run["id"]
    done = await runner_of(app_client).wait(run["id"])
    assert done.status == "succeeded", done.error

    profile = (await app_client.get("/api/v1/profile")).json()
    assert profile["version"] == 1 and profile["status"] == "ready"
    assert profile["experiences"][0]["title"] == "Senior Software Engineer"
    assert profile["conflicts"] == []
    me = (await app_client.get("/api/v1/me")).json()
    assert me["onboarding_step"] == "profile"
    db = app_client.app.state.db  # type: ignore[attr-defined]
    stored = await db["profiles"].find_one({"user_id": ObjectId(ravi)})
    assert len(stored["embedding"]) == 64
    usage = await db["llm_usage"].count_documents(
        {"user_id": ObjectId(ravi), "graph": "profile_ingestion"}
    )
    assert usage == 2


async def test_resume_only_saves_without_interrupt(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    await upload(app_client, "ravi_resume.docx")
    run = await build(app_client)
    assert run["status"] == "succeeded", run
    assert run["stats"]["version"] == 1
    profile = (await app_client.get("/api/v1/profile")).json()
    assert profile["experiences"][0]["title"] == "SDE III"


async def test_scanned_pdf_fails_with_user_facing_error(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    await upload(app_client, "scanned.pdf")
    run = await build(app_client)
    assert run["status"] == "failed"
    assert run["error"] == "This PDF looks like an image. Please upload a text PDF or DOCX."
    docs = (await app_client.get("/api/v1/documents")).json()
    assert docs[0]["parse_status"] == "failed"


async def test_build_requires_resume(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await app_client.post("/api/v1/profile/build")
    assert r.status_code == 409 and r.json()["error"]["code"] == "resume_required"
    assert (await app_client.get("/api/v1/profile")).status_code == 404
