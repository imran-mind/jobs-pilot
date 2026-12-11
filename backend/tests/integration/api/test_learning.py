import httpx
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.models.job import CompanyInfo, JobLocation, NormalizedJob
from app.models.match import Match, MatchBreakdown


async def seed_match(
    db: Db,
    clock: FixedClock,
    uid: ObjectId,
    n: int,
    *,
    company: str = "Northwind Pay",
    industry: str | None = "Fintech",
    seniority: int = 80,
    skills: int = 80,
) -> str:
    job, _ = await JobRepository(db, clock).upsert_from_source(
        NormalizedJob(
            source="fixtures",
            source_job_id=f"learn-{uid}-{n}",
            url=f"https://jobs.example.com/l{n}",
            apply_url=f"https://jobs.example.com/l{n}/apply",
            title=f"Backend Engineer {n}",
            title_normalized=f"backend engineer {n}",
            company=company,
            company_normalized=company.lower(),
            company_info=CompanyInfo(industry=industry),
            locations=[JobLocation(raw="Bangalore, IN", city="Bangalore", country_code="IN")],
            description_text="Build things.",
        )
    )
    m = await MatchRepository(db, clock).upsert_scored(
        Match(
            user_id=uid,
            job_id=job.oid,
            profile_version=1,
            score=80,
            breakdown=MatchBreakdown(skills=skills, seniority=seniority, domain=60, semantic=60),
        )
    )
    return m.id_str


async def feedback(client: httpx.AsyncClient, match_id: str, kind: str, reason: str | None = None):
    body = {"match_id": match_id, "kind": kind} | ({"reason": reason} if reason else {})
    r = await client.post("/api/v1/feedback", json=body)
    assert r.status_code == 201, r.text


async def test_learns_weights_after_enough_feedback(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    uid = ObjectId(ravi)
    body = (await app_client.get("/api/v1/learning")).json()
    assert body["active"] is False and body["feedback_used"] == 0 and body["min_feedback"] == 6
    assert body["weights"] == body["defaults"] and body["explanations"] == []

    for n in range(5):
        liked = await seed_match(db, clock, uid, n, seniority=95, skills=70)
        await feedback(app_client, liked, "good_fit")
    for n in range(5, 10):
        disliked = await seed_match(db, clock, uid, n, seniority=30, skills=90)
        await feedback(app_client, disliked, "not_for_me", "too_junior")

    body = (await app_client.get("/api/v1/learning")).json()
    assert body["active"] is True and body["feedback_used"] == 10
    assert body["weights"]["seniority"] > body["defaults"]["seniority"]
    assert abs(sum(body["weights"].values()) - 1) < 1e-6
    assert all(abs(d) <= 0.1 + 1e-9 for d in body["deltas"].values())
    assert body["explanations"][0].startswith("Seniority fit counts more")

    # Matching uses them: the graph's state carries the learned weights.
    from app.services.learning_store import weights_for

    w = await weights_for(db, clock, app_client.app.state.settings, uid)  # type: ignore[attr-defined]
    assert w.seniority == body["weights"]["seniority"]

    # Isolation: the other user learned nothing.
    assert (await other_client.get("/api/v1/learning")).json()["active"] is False

    # Reset goes back to defaults.
    assert (await app_client.delete("/api/v1/learning")).status_code == 204
    after = (await app_client.get("/api/v1/learning")).json()
    assert after["active"] is False and after["weights"] == after["defaults"]


async def test_suggestions_after_repeated_company_reasons(
    app_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    ravi: str,
    db: Db,
    clock: FixedClock,
) -> None:
    uid = ObjectId(ravi)
    a = await seed_match(db, clock, uid, 20, company="CoinVault", industry="Crypto")
    await feedback(app_client, a, "not_for_me", "company")
    first = (await app_client.get("/api/v1/suggestions")).json()
    assert [(s["kind"], s["value"]) for s in first] == [("exclude_company", "CoinVault")]

    b = await seed_match(db, clock, uid, 21, company="TokenHub", industry="Crypto")
    await feedback(app_client, b, "not_for_me", "company")
    pending = (await app_client.get("/api/v1/suggestions")).json()
    assert sorted((s["kind"], s["value"]) for s in pending) == [
        ("exclude_company", "CoinVault"),
        ("exclude_company", "TokenHub"),
        ("exclude_industry", "Crypto"),
    ]
    industry = next(s for s in pending if s["kind"] == "exclude_industry")
    assert industry["evidence"] == 2 and industry["message"].startswith("Stop showing Crypto")

    # Other users can't see or act on them.
    assert (await other_client.get("/api/v1/suggestions")).json() == []
    r = await other_client.post(f"/api/v1/suggestions/{industry['id']}/accept")
    assert r.status_code == 404

    # Accept adds a hard filter; dismiss means never again.
    r = await app_client.post(f"/api/v1/suggestions/{industry['id']}/accept")
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    prefs = (await app_client.get("/api/v1/preferences")).json()
    assert prefs["excluded_industries"] == ["Crypto"]
    coin = next(s for s in pending if s["value"] == "CoinVault")
    assert (await app_client.post(f"/api/v1/suggestions/{coin['id']}/dismiss")).json()[
        "status"
    ] == "dismissed"

    # More feedback doesn't resurrect decided suggestions.
    c = await seed_match(db, clock, uid, 22, company="CoinVault", industry="Crypto")
    await feedback(app_client, c, "not_for_me", "company")
    left = (await app_client.get("/api/v1/suggestions")).json()
    assert [s["value"] for s in left] == ["TokenHub"]
    history = (await app_client.get("/api/v1/suggestions", params={"status": "dismissed"})).json()
    assert [s["value"] for s in history] == ["CoinVault"]
    assert (await app_client.post("/api/v1/suggestions/nope/accept")).status_code == 404


async def test_learning_requires_sign_in(app_client: httpx.AsyncClient) -> None:
    assert (await app_client.get("/api/v1/learning")).status_code == 401
    assert (await app_client.get("/api/v1/suggestions")).status_code == 401
