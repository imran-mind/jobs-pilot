import httpx
import pytest
from bson import ObjectId
from fastapi import FastAPI

from app.agents.runner import AgentRunner

pytestmark = pytest.mark.integration


def runner_of(client: httpx.AsyncClient) -> AgentRunner:
    app: FastAPI = client.app  # type: ignore[attr-defined]
    r: AgentRunner = app.state.runner
    return r


async def test_echo_graph_runs_to_succeeded(app_client: httpx.AsyncClient, ravi: str) -> None:
    runner = runner_of(app_client)
    run = await runner.start_run("echo", {"text": "hello"}, ObjectId(ravi))
    done = await runner.wait(run.oid)
    assert done.status == "succeeded"
    assert done.stats == {"length": 5}
    assert done.finished_at is not None

    r = await app_client.get(f"/api/v1/agent-runs/{run.id_str}")
    assert r.status_code == 200
    assert r.json()["status"] == "succeeded" and r.json()["graph"] == "echo"


async def test_failing_node_marks_run_failed(app_client: httpx.AsyncClient, ravi: str) -> None:
    runner = runner_of(app_client)
    run = await runner.start_run("echo", {"text": "x", "fail": True}, ObjectId(ravi))
    done = await runner.wait(run.oid)
    assert done.status == "failed"
    assert done.error == "echo failed on purpose"


async def test_interrupt_then_resume(app_client: httpx.AsyncClient, ravi: str) -> None:
    runner = runner_of(app_client)
    run = await runner.start_run("echo", {"text": "hi", "ask": True}, ObjectId(ravi))
    waiting = await runner.wait(run.oid)
    assert waiting.status == "needs_input"
    assert waiting.needs_input == {"question": "confirm HI?"}
    body = (await app_client.get(f"/api/v1/agent-runs/{run.id_str}")).json()
    assert body["needs_input"] == {"question": "confirm HI?"}

    await runner.resume_run(run.oid, "yes")
    done = await runner.wait(run.oid)
    assert done.status == "succeeded"


async def test_other_users_run_is_404(
    app_client: httpx.AsyncClient, other_client: httpx.AsyncClient, ravi: str
) -> None:
    runner = runner_of(app_client)
    run = await runner.start_run("echo", {"text": "secret"}, ObjectId(ravi))
    await runner.wait(run.oid)
    r = await other_client.get(f"/api/v1/agent-runs/{run.id_str}")
    assert r.status_code == 404
    assert (await other_client.get("/api/v1/agent-runs/not-an-id")).status_code == 404


async def test_run_requires_auth(app_client: httpx.AsyncClient) -> None:
    assert (await app_client.get(f"/api/v1/agent-runs/{ObjectId()}")).status_code == 401


async def test_shutdown_marks_in_flight_run_failed(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    import asyncio

    runner = runner_of(app_client)
    run = await runner.start_run("echo", {"text": "slow", "sleep": 30}, ObjectId(ravi))
    await asyncio.sleep(0.2)
    await asyncio.wait_for(runner.shutdown(), 5)
    done = await runner.runs.get(run.oid)
    assert done is not None
    assert done.status == "failed" and done.error == "interrupted by shutdown"
