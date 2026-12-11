import httpx
import pytest

from tests.integration.agents.test_profile_ingestion import build
from tests.integration.api.test_documents import upload

pytestmark = pytest.mark.integration


async def test_defaults_before_save_prefilled_from_profile(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    await upload(app_client, "ravi_resume.pdf")
    await build(app_client)
    r = await app_client.get("/api/v1/preferences")
    body = r.json()
    assert body["saved"] is False
    assert body["match_threshold"] == 75 and body["max_jobs_per_digest"] == 10
    assert body["delivery_time"] == "08:00" and body["frequency"] == "daily"
    assert body["tailored_resumes_enabled"] is True and body["tailor_top_k"] == 3
    assert body["target_titles"][0] == "Senior Backend Engineer"
    assert body["locations"][0] == {
        "label": "Bangalore",
        "city": "Bangalore",
        "country_code": "IN",
        "kind": "city",
        "region": None,
    }


VALID = {
    "target_titles": ["Senior Backend Engineer", " Staff Engineer "],
    "locations": [{"label": "bengaluru"}, {"label": "Remote"}, {"label": "Remote Europe"}],
    "work_modes": ["remote", "hybrid"],
    "salary_floor": {"amount": 4500000, "currency": "INR"},
    "excluded_companies": ["Globex"],
    "work_authorization": [{"country_code": "IN", "status": "citizen"}],
    "match_threshold": 80,
    "max_jobs_per_digest": 5,
    "delivery_time": "07:30",
    "frequency": "weekdays",
}


async def test_round_trip_normalizes_locations(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await app_client.put("/api/v1/preferences", json=VALID)
    assert r.status_code == 200, r.text
    body = (await app_client.get("/api/v1/preferences")).json()
    assert body["saved"] is True
    assert body["target_titles"] == ["Senior Backend Engineer", "Staff Engineer"]
    assert [(loc["label"], loc["kind"]) for loc in body["locations"]] == [
        ("Bangalore", "city"),
        ("Remote · global", "remote_global"),
        ("Remote · EU", "remote_region"),
    ]
    assert body["match_threshold"] == 80 and body["frequency"] == "weekdays"


@pytest.mark.parametrize(
    "patch",
    [
        {"match_threshold": 101},
        {"max_jobs_per_digest": 7},
        {"delivery_time": "25:00"},
        {"frequency": "hourly"},
        {"salary_floor": {"amount": 1, "currency": "rupees"}},
        {"work_modes": ["office"]},
    ],
)
async def test_validation_errors(app_client: httpx.AsyncClient, ravi: str, patch: dict) -> None:  # type: ignore[type-arg]
    r = await app_client.put("/api/v1/preferences", json={**VALID, **patch})
    assert r.status_code == 422


async def test_user_isolation(
    app_client: httpx.AsyncClient, other_client: httpx.AsyncClient, ravi: str
) -> None:
    await app_client.put("/api/v1/preferences", json=VALID)
    assert (await other_client.get("/api/v1/preferences")).json()["saved"] is False


async def test_activate_requires_profile_then_pause_resume(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    r = await app_client.post("/api/v1/agent/activate")
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_required"
    await upload(app_client, "ravi_resume.pdf")
    await build(app_client)
    r = await app_client.post("/api/v1/agent/activate")
    assert r.json()["error"]["code"] == "preferences_required"
    await app_client.put("/api/v1/preferences", json=VALID)
    r = await app_client.post("/api/v1/agent/activate")
    assert r.status_code == 200
    assert r.json()["agent"]["status"] == "active" and r.json()["onboarding_step"] == "done"
    # VALID delivers 07:30 IST on weekdays. It is Fri 08:00 IST, so the next is Mon 14 Dec.
    assert r.json()["agent"]["next_digest_at"].startswith("2026-12-14T02:00")

    r = await app_client.post("/api/v1/agent/pause", json={"days": 7})
    assert r.json()["agent"]["status"] == "paused"
    assert r.json()["agent"]["paused_until"].startswith("2026-12-18")
    assert r.json()["agent"]["next_digest_at"] is None
    r = await app_client.post("/api/v1/agent/resume")
    assert r.json()["agent"]["status"] == "active" and r.json()["agent"]["paused_until"] is None
    assert r.json()["agent"]["next_digest_at"] is not None


async def test_onboarding_step_cannot_go_backwards(
    app_client: httpx.AsyncClient, ravi: str
) -> None:
    r = await app_client.patch("/api/v1/me", json={"onboarding_step": "preferences"})
    assert r.json()["onboarding_step"] == "preferences"
    r = await app_client.patch("/api/v1/me", json={"onboarding_step": "profile"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "onboarding_backwards"
