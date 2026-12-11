from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from bson import ObjectId

from app.api.v1.jobs import get_fetch_client
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.jobs import JobRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.llm.fakes import FakeEmbeddings
from app.models.preferences import PreferencesContent
from app.services import job_submit, profile_merge
from app.services.locations import normalize_location
from tests.helpers import ravi_profile_content

PAGE = (Path(__file__).parents[2] / "fixtures" / "pages" / "job_posting.html").read_text()
JD = (
    "Senior Backend Engineer, Payments at Acme Fintech (Bangalore, hybrid).\n"
    "• 6+ years building backend services in Java\n"
    "• Kafka and event-driven systems\n"
    "• Payments or ledger experience\n"
    "• Mentor other engineers and own services end to end\n"
)


@pytest.fixture
async def onboarded(app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock) -> str:
    uid = ObjectId(ravi)
    content = await ravi_profile_content()
    emb = await FakeEmbeddings(64).aembed_query(profile_merge.embedding_text(content))
    await ProfileRepository(db, clock).save_new_version(uid, content, "test", emb)
    await PreferencesRepository(db, clock).upsert(
        uid,
        PreferencesContent.model_validate(
            # Bar of 95: a pasted job is scored and kept whatever the bar.
            {"locations": [normalize_location("Pune")], "match_threshold": 95}
        ),
    )
    return ravi


@pytest.fixture
def public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    async def resolve(host: str) -> list[str]:
        return ["93.184.215.14"]

    monkeypatch.setattr(job_submit, "_resolve", resolve)


@pytest.fixture
def fetch_client(app_client: httpx.AsyncClient) -> None:
    async def client() -> AsyncIterator[httpx.AsyncClient]:
        async with httpx.AsyncClient() as c:
            yield c

    app_client.app.dependency_overrides[get_fetch_client] = client  # type: ignore[attr-defined]


async def finish(app_client: httpx.AsyncClient, run_id: str) -> dict[str, Any]:
    run = await app_client.app.state.runner.wait(run_id)  # type: ignore[attr-defined]
    assert run.status == "succeeded", run.error
    body: dict[str, Any] = (await app_client.get(f"/api/v1/agent-runs/{run_id}")).json()
    return body


async def test_pasted_description_is_scored_and_opens_as_a_match(
    app_client: httpx.AsyncClient, onboarded: str, db: Db, clock: FixedClock
) -> None:
    r = await app_client.post("/api/v1/jobs/submit", json={"description_text": JD})
    assert r.status_code == 202, r.text
    run = await finish(app_client, r.json()["run_id"])
    match_id = run["output_ref"]["match_id"]

    detail = (await app_client.get(f"/api/v1/matches/{match_id}")).json()
    assert detail["job"]["source"] == "user_submitted"
    assert detail["job"]["title"].startswith("Senior Backend Engineer, Payments")
    assert 0 <= detail["score"] < 95  # kept below the bar
    assert detail["filters"]["location"] == "unknown"  # pasted text names no parsed location

    job = await JobRepository(db, clock).get(ObjectId(r.json()["job_id"]))
    assert job is not None and job.submitted_by == ObjectId(onboarded)
    assert job.analysis is not None and job.embedding is not None


async def test_url_is_fetched_once_and_parsed(
    app_client: httpx.AsyncClient, onboarded: str, public_dns: None, fetch_client: None
) -> None:
    with respx.mock(assert_all_called=True) as mock:
        route = mock.get("https://jobs.example.com/northwind/42").respond(
            200, html=PAGE, headers={"Content-Type": "text/html; charset=utf-8"}
        )
        r = await app_client.post(
            "/api/v1/jobs/submit", json={"url": "https://jobs.example.com/northwind/42"}
        )
    assert r.status_code == 202, r.text
    assert route.call_count == 1
    run = await finish(app_client, r.json()["run_id"])
    detail = (await app_client.get(f"/api/v1/matches/{run['output_ref']['match_id']}")).json()
    assert detail["job"]["title"] == "Staff Backend Engineer, Ledger"
    assert detail["job"]["company"] == "Northwind Pay"
    assert detail["job"]["apply_url"] == "https://jobs.example.com/northwind/42"
    # Bangalore is outside Ravi's only city (Pune): scored anyway, failing filter reported.
    assert detail["filters"]["location"] == "fail"
    assert detail["filter_notes"]["location"]


async def test_linkedin_url_is_never_fetched(
    app_client: httpx.AsyncClient, onboarded: str, fetch_client: None
) -> None:
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as mock:
        route = mock.get(url__regex=r".*").respond(200)
        r = await app_client.post(
            "/api/v1/jobs/submit", json={"url": "https://www.linkedin.com/jobs/view/4012345"}
        )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "paste_description_required"
    assert route.call_count == 0
    # With the description pasted, the LinkedIn link is kept as the apply link.
    r2 = await app_client.post(
        "/api/v1/jobs/submit",
        json={"url": "https://www.linkedin.com/jobs/view/4012345", "description_text": JD},
    )
    assert r2.status_code == 202


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8000/api/v1/health", "http://169.254.169.254/computeMetadata/v1/"]
)
async def test_private_addresses_are_refused(
    app_client: httpx.AsyncClient, onboarded: str, url: str
) -> None:
    r = await app_client.post("/api/v1/jobs/submit", json={"url": url})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "paste_description_required"


async def test_validation_auth_and_profile(
    app_client: httpx.AsyncClient, other_client: httpx.AsyncClient, onboarded: str
) -> None:
    assert (await app_client.post("/api/v1/jobs/submit", json={})).status_code == 422
    r = await other_client.post("/api/v1/jobs/submit", json={"description_text": JD})
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_required"
    await app_client.post("/api/v1/auth/sign-out")
    assert (
        await app_client.post("/api/v1/jobs/submit", json={"description_text": JD})
    ).status_code == 401
