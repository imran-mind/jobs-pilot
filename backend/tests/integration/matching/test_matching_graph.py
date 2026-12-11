import pytest
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.deps import Deps
from app.agents.matching.graph import run_matching
from app.agents.runner import AgentRunner
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.services.retrieval import retrieve_candidates
from tests.integration.matching.conftest import RaviFactory

pytestmark = pytest.mark.integration


async def _company_titles(deps: Deps, uid: object) -> list[tuple[int, str]]:
    jobs = JobRepository(deps.db, deps.clock)
    out = []
    for m in await MatchRepository(deps.db, deps.clock).list_for_user(uid):  # type: ignore[arg-type]
        j = await jobs.get(m.job_id)
        assert j is not None
        out.append((m.score, f"{j.company}: {j.title}"))
    return out


async def test_ravi_gets_expected_matches_in_order(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    uid = await make_ravi()
    state = await run_matching(pool_deps, uid)

    got = await _company_titles(pool_deps, uid)
    assert [t for _, t in got] == [
        "Northwind Pay: Senior Backend Engineer, Payments",
        "Lumen Commerce: Senior Software Engineer, Platform",
        "Quill Health: Backend Engineer (Python)",
    ]
    assert all(score >= 60 for score, _ in got)
    stats = state["stats"]
    assert stats["candidates"] == 9
    # Pune and Hyderabad (not my cities) and Berlin (on-site abroad) are hard-filtered.
    assert stats["filtered_out"] == {"location": 3}
    assert stats["passed_threshold"] == stats["persisted"] == 3

    top = (await MatchRepository(pool_deps.db, pool_deps.clock).list_for_user(uid))[0]
    assert top.breakdown.llm_adjustment == 4
    assert top.why_fits[0].startswith("Years of Java")
    kafka = next(r for r in top.requirements if r.text == "Kafka")
    assert "not_a_real_id" not in kafka.evidence_ids  # invented evidence dropped
    assert top.profile_version == 1 and top.status == "new"
    assert set(top.filters) >= {"location", "salary", "work_mode"}
    # Fallback explanations when the model gives none.
    lumen = (await MatchRepository(pool_deps.db, pool_deps.clock).list_for_user(uid))[1]
    assert lumen.why_fits and lumen.why_fits[0].startswith("You have 3 of the must-haves")


async def test_onsite_job_in_another_city_never_appears(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    uid = await make_ravi(match_threshold=0)
    await run_matching(pool_deps, uid)
    titles = [t for _, t in await _company_titles(pool_deps, uid)]
    assert not any("Tessera Bank" in t or "Riverstone" in t or "Kestrel" in t for t in titles)
    assert not any("Data Entry" in t for t in titles)  # scam
    assert not any("Granite" in t for t in titles)  # older than 14 days


async def test_never_pads_and_respects_cap(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    uid = await make_ravi(match_threshold=90)
    state = await run_matching(pool_deps, uid)
    assert state["stats"]["persisted"] == 1
    uid2 = await make_ravi(match_threshold=0, max_jobs_per_digest=5)
    state2 = await run_matching(pool_deps, uid2)
    assert state2["stats"]["persisted"] == 5


async def test_already_sent_job_never_reappears(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    uid = await make_ravi()
    await run_matching(pool_deps, uid)
    repo = MatchRepository(pool_deps.db, pool_deps.clock)
    first = (await repo.list_for_user(uid))[0]
    await repo.coll.update_one({"_id": first.id}, {"$set": {"status": "sent"}})
    state = await run_matching(pool_deps, uid)
    assert state["stats"]["persisted"] == 2
    again = await repo.get_for_job(uid, first.job_id)
    assert again is not None and again.status == "sent" and again.updated_at == first.updated_at


async def test_paste_a_job_scores_given_ids_without_threshold(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    uid = await make_ravi(match_threshold=95)
    job = await JobRepository(pool_deps.db, pool_deps.clock).get_by_source("fixtures", "fx-1006")
    assert job is not None
    state = await run_matching(pool_deps, uid, [job.oid])
    assert state["stats"]["persisted"] == 1
    m = await MatchRepository(pool_deps.db, pool_deps.clock).get_for_job(uid, job.oid)
    assert m is not None and m.score < 50  # frontend role, low fit, still scored


async def test_runs_through_agent_runner_with_stats(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    uid = await make_ravi()
    runner = AgentRunner(pool_deps, InMemorySaver())
    run = await runner.run_to_completion("matching", {"user_id": str(uid)}, uid)
    assert run.status == "succeeded", run.error
    assert run.stats["persisted"] == 3 and len(run.output_ref["match_ids"]) == 3
    m = (await MatchRepository(pool_deps.db, pool_deps.clock).list_for_user(uid))[0]
    assert m.run_id == run.id


async def test_retrieval_excludes_ids_and_old_jobs(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    uid = await make_ravi()
    profile = await ProfileRepository(pool_deps.db, pool_deps.clock).get_current(uid)
    prefs = await PreferencesRepository(pool_deps.db, pool_deps.clock).get(uid)
    assert profile is not None and prefs is not None
    jobs = JobRepository(pool_deps.db, pool_deps.clock)
    north = await jobs.get_by_source("fixtures", "fx-1001")
    assert north is not None
    found = await retrieve_candidates(
        jobs, profile, prefs, {north.oid}, pool_deps.clock.now(), pool_deps.settings
    )
    ids = {c.job.source_job_id for c in found}
    assert "fx-1001" not in ids  # excluded
    assert "fx-2001" not in ids  # duplicate of fx-1001
    assert "fx-3002" not in ids  # posted 45 days ago
    assert {"fx-1002", "fx-1003", "fx-1005"} <= ids
    pool_deps.clock.advance(days=30)  # type: ignore[attr-defined]
    later = await retrieve_candidates(
        jobs, profile, prefs, set(), pool_deps.clock.now(), pool_deps.settings
    )
    assert later == []
