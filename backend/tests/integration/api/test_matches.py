from datetime import timedelta

import httpx
import pytest
from bson import ObjectId

from app.core.clock import FixedClock
from app.db.client import Db
from app.db.repositories.digests import DigestRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.models.digest import Digest
from app.models.job import CompanyInfo, JobLocation, NormalizedJob
from app.models.match import Match, MatchBreakdown
from app.models.tailored_resume import TailoredResumeDoc

pytestmark = pytest.mark.integration


async def seed(db: Db, clock: FixedClock, uid: ObjectId, scores: list[int]) -> list[ObjectId]:
    jobs, matches = JobRepository(db, clock), MatchRepository(db, clock)
    out = []
    for n, score in enumerate(scores):
        job, _ = await jobs.upsert_from_source(
            NormalizedJob(
                source="fixtures",
                source_job_id=f"{uid}-{n}",
                url=f"https://jobs.example.com/{n}",
                apply_url=f"https://jobs.example.com/{n}/apply",
                title=f"Backend Engineer {n}",
                title_normalized=f"backend engineer {n}",
                company="Northwind Pay",
                company_normalized="northwind pay",
                company_info=CompanyInfo(about="Payments for small shops", size="200-500"),
                locations=[JobLocation(raw="Bangalore, IN", city="Bangalore", country_code="IN")],
                description_text="Build the ledger.",
            )
        )
        m = await matches.upsert_scored(
            Match(
                user_id=uid,
                job_id=job.oid,
                profile_version=1,
                score=score,
                breakdown=MatchBreakdown(skills=90, seniority=100, domain=80, semantic=60),
                why_fits=["Kafka at Flipkart"],
                gaps=["No AWS"],
                filters={"salary": "unknown"},
                filter_notes={"salary": "salary not listed"},
            )
        )
        out.append(m.oid)
    return out


async def test_list_filter_paginate_and_jobs_checked(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    ids = await seed(db, clock, ObjectId(ravi), [70, 95, 82, 60, 88])
    r = await app_client.get("/api/v1/matches", params={"limit": 2})
    body = r.json()
    assert [c["score"] for c in body["items"]] == [95, 88]
    assert body["jobs_checked"] is None
    card = body["items"][0]
    assert card["job"]["location"] == "Bangalore, IN" and card["job"]["company"] == "Northwind Pay"
    assert card["why_fits"] == ["Kafka at Flipkart"] and card["has_tailored_resume"] is False
    r2 = await app_client.get("/api/v1/matches", params={"limit": 2, "cursor": body["next_cursor"]})
    r3 = await app_client.get(
        "/api/v1/matches", params={"limit": 2, "cursor": r2.json()["next_cursor"]}
    )
    assert [c["score"] for c in r2.json()["items"]] == [82, 70]
    assert [c["score"] for c in r3.json()["items"]] == [60] and r3.json()["next_cursor"] is None

    assert len((await app_client.get("/api/v1/matches?min_score=80")).json()["items"]) == 3
    assert len((await app_client.get("/api/v1/matches?date=today")).json()["items"]) == 5
    yesterday = (clock.now() - timedelta(days=1)).date().isoformat()
    assert (await app_client.get(f"/api/v1/matches?date={yesterday}")).json()["items"] == []
    await app_client.post(f"/api/v1/matches/{ids[0]}/status", json={"status": "saved"})
    saved = (await app_client.get("/api/v1/matches?status=saved")).json()["items"]
    assert [c["id"] for c in saved] == [str(ids[0])]
    either = await app_client.get("/api/v1/matches?status=saved&status=new")
    assert len(either.json()["items"]) == 5

    await DigestRepository(db, clock).claim(
        Digest(user_id=ObjectId(ravi), digest_date="2026-12-11", status="sent", jobs_checked=412)
    )
    assert (await app_client.get("/api/v1/matches")).json()["jobs_checked"] == 412
    assert (await app_client.get("/api/v1/matches?cursor=bad")).status_code == 400


async def test_detail(app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock) -> None:
    (mid,) = await seed(db, clock, ObjectId(ravi), [91])
    match = await MatchRepository(db, clock).get(ObjectId(ravi), mid)
    assert match is not None
    await TailoredResumeRepository(db, clock).claim(
        TailoredResumeDoc(
            user_id=ObjectId(ravi),
            match_id=mid,
            job_id=match.job_id,
            profile_version=1,
            status="ready",
        )
    )
    body = (await app_client.get(f"/api/v1/matches/{mid}")).json()
    assert body["job"]["description_text"] == "Build the ledger."
    assert body["job"]["company_info"]["size"] == "200-500"
    assert body["breakdown"]["skills"] == 90 and body["filter_notes"]["salary"]
    assert body["tailored_resume"] == {"status": "ready", "changes": 0}
    assert body["has_tailored_resume"] is True and body["feedback"] == []
    assert (await app_client.get(f"/api/v1/matches/{ObjectId()}")).status_code == 404


async def test_status_transitions_and_undo(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    (mid,) = await seed(db, clock, ObjectId(ravi), [91])
    url = f"/api/v1/matches/{mid}/status"
    assert (await app_client.post(url, json={"status": "applied"})).json()["status"] == "applied"
    assert (await app_client.post(url, json={"status": "new"})).json()["status"] == "new"
    await MatchRepository(db, clock).mark_sent(ObjectId(ravi), [mid], ObjectId())
    assert (await app_client.post(url, json={"status": "dismissed"})).json()[
        "status"
    ] == "dismissed"
    assert (await app_client.post(url, json={"status": "new"})).json()["status"] == "sent"
    assert (await app_client.post(url, json={"status": "sent"})).status_code == 422


async def test_feedback_rows_idempotent_and_applied_sets_status(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    (mid,) = await seed(db, clock, ObjectId(ravi), [91])
    body = {"match_id": str(mid), "kind": "not_for_me", "reason": "too_junior"}
    first = await app_client.post("/api/v1/feedback", json=body)
    assert first.status_code == 201 and first.json()["created"] is True
    again = await app_client.post("/api/v1/feedback", json={**body, "note": "Too junior"})
    assert again.json()["created"] is False and again.json()["id"] == first.json()["id"]
    assert again.json()["note"] == "Too junior"
    await app_client.post("/api/v1/feedback", json={"match_id": str(mid), "kind": "applied"})
    detail = (await app_client.get(f"/api/v1/matches/{mid}")).json()
    assert detail["status"] == "applied"
    assert sorted(detail["feedback"]) == ["applied", "not_for_me"]
    bad = await app_client.post("/api/v1/feedback", json={**body, "kind": "love_it"})
    assert bad.status_code == 422


async def test_stats_math(
    app_client: httpx.AsyncClient, ravi: str, db: Db, clock: FixedClock
) -> None:
    uid = ObjectId(ravi)
    ids = await seed(db, clock, uid, [91, 85, 80])
    await MatchRepository(db, clock).mark_sent(uid, ids, ObjectId())
    match = await MatchRepository(db, clock).get(uid, ids[0])
    assert match is not None
    await TailoredResumeRepository(db, clock).claim(
        TailoredResumeDoc(
            user_id=uid, match_id=ids[0], job_id=match.job_id, profile_version=1, status="ready"
        )
    )
    await app_client.post(f"/api/v1/matches/{ids[1]}/status", json={"status": "applied"})
    await app_client.post("/api/v1/feedback", json={"match_id": str(ids[2]), "kind": "good_fit"})
    stats = (await app_client.get("/api/v1/matches/stats?range=week")).json()
    # 3 sent × 8 min + 1 tailored × 25 min = 49 min
    assert stats == {
        "range": "week",
        "sent": 3,
        "applied": 1,
        "good_fit": 1,
        "tailored": 1,
        "est_hours_saved": 0.8,
    }


async def test_user_isolation(
    app_client: httpx.AsyncClient,
    ravi: str,
    other_client: httpx.AsyncClient,
    db: Db,
    clock: FixedClock,
) -> None:
    (mid,) = await seed(db, clock, ObjectId(ravi), [91])
    assert (await other_client.get("/api/v1/matches")).json()["items"] == []
    assert (await other_client.get(f"/api/v1/matches/{mid}")).status_code == 404
    r = await other_client.post(f"/api/v1/matches/{mid}/status", json={"status": "saved"})
    assert r.status_code == 404
    fb = await other_client.post(
        "/api/v1/feedback", json={"match_id": str(mid), "kind": "good_fit"}
    )
    assert fb.status_code == 404
    assert (await other_client.get("/api/v1/matches/stats")).json()["sent"] == 0
