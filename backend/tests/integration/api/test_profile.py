import httpx
import pytest

from tests.integration.agents.test_profile_ingestion import build
from tests.integration.api.test_documents import upload

pytestmark = pytest.mark.integration


@pytest.fixture
async def profile(app_client: httpx.AsyncClient, ravi: str) -> dict:  # type: ignore[type-arg]
    await upload(app_client, "ravi_resume.pdf")
    run = await build(app_client)
    assert run["status"] == "succeeded"
    return (await app_client.get("/api/v1/profile")).json()  # type: ignore[no-any-return]


async def test_patch_creates_new_version(app_client: httpx.AsyncClient, profile: dict) -> None:  # type: ignore[type-arg]
    r = await app_client.patch(
        "/api/v1/profile", json={"summary": "Payments backend engineer.", "seniority": "staff"}
    )
    assert r.status_code == 200
    assert r.json()["version"] == 2 and r.json()["seniority"] == "staff"
    versions = (await app_client.get("/api/v1/profile/versions")).json()
    assert versions[0] == {
        **versions[0],
        "version": 2,
        "change_summary": "Edited seniority, summary",
    }


async def test_experience_crud_recomputes_evidence(
    app_client: httpx.AsyncClient, profile: dict
) -> None:  # type: ignore[type-arg]
    body = {
        "company": "Acme",
        "title": "Rust Engineer",
        "start": "2016-01",
        "end": "2017-05",
        "bullets": ["Wrote Rust services"],
        "skills": ["Rust"],
    }
    r = await app_client.post("/api/v1/profile/experiences", json=body)
    assert r.status_code == 201
    p = r.json()
    acme = next(e for e in p["experiences"] if e["company"] == "Acme")
    rust = next(s for s in p["skills"] if s["canonical"] == "rust")
    assert rust["evidence"] == [acme["id"]] and rust["years_used"] == 1.4

    r = await app_client.patch(
        f"/api/v1/profile/experiences/{acme['id']}",
        json={"bullets": ["Wrote Rust services", "Ran Kafka"]},
    )
    bullets = next(e for e in r.json()["experiences"] if e["id"] == acme["id"])["bullets"]
    assert [b["text"] for b in bullets] == ["Wrote Rust services", "Ran Kafka"]
    assert bullets[0]["id"] == acme["bullets"][0]["id"]

    r = await app_client.delete(f"/api/v1/profile/experiences/{acme['id']}")
    assert r.status_code == 200
    assert all(s["canonical"] != "rust" for s in r.json()["skills"])
    assert r.json()["version"] == 4


async def test_experience_validation(app_client: httpx.AsyncClient, profile: dict) -> None:  # type: ignore[type-arg]
    bad_date = {"company": "A", "title": "B", "start": "2020-13"}
    assert (await app_client.post("/api/v1/profile/experiences", json=bad_date)).status_code == 422
    backwards = {"company": "A", "title": "B", "start": "2021-01", "end": "2020-01"}
    assert (await app_client.post("/api/v1/profile/experiences", json=backwards)).status_code == 422
    assert (
        await app_client.post("/api/v1/profile/experiences", json={"company": "", "title": "B"})
    ).status_code == 422
    assert (
        await app_client.patch("/api/v1/profile/experiences/exp_99", json={"title": "x"})
    ).status_code == 404


async def test_skill_crud_marks_user_added(app_client: httpx.AsyncClient, profile: dict) -> None:  # type: ignore[type-arg]
    r = await app_client.post("/api/v1/profile/skills", json={"name": "golang"})
    assert r.status_code == 409  # Go is already there from evidence
    r = await app_client.post("/api/v1/profile/skills", json={"name": "Terraform"})
    tf = next(s for s in r.json()["skills"] if s["canonical"] == "terraform")
    assert tf["user_added"] is True and tf["name"] == "Terraform"
    r = await app_client.patch(f"/api/v1/profile/skills/{tf['id']}", json={"name": "Pulumi"})
    assert any(s["name"] == "Pulumi" for s in r.json()["skills"])
    r = await app_client.delete(f"/api/v1/profile/skills/{tf['id']}")
    assert all(s["name"] != "Pulumi" for s in r.json()["skills"])
    # user-added skills survive experience edits
    r = await app_client.post("/api/v1/profile/skills", json={"name": "Elixir"})
    exp_id = r.json()["experiences"][0]["id"]
    r = await app_client.patch(f"/api/v1/profile/experiences/{exp_id}", json={"location": "Remote"})
    assert any(s["canonical"] == "elixir" and s["user_added"] for s in r.json()["skills"])


async def test_profile_is_invisible_to_other_users(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    profile: dict,  # type: ignore[type-arg]
) -> None:
    assert (await other_client.get("/api/v1/profile")).status_code == 404
    exp_id = profile["experiences"][0]["id"]
    assert (
        await other_client.patch(f"/api/v1/profile/experiences/{exp_id}", json={"title": "x"})
    ).status_code == 404


async def test_profile_requires_auth(app_client: httpx.AsyncClient) -> None:
    assert (await app_client.get("/api/v1/profile")).status_code == 401
