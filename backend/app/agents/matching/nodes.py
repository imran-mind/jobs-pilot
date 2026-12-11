"""Matching nodes (docs/agents.md §5). The score is computed by code; the LLM only explains
and nudges it within −15..+10."""

import asyncio
import json
from datetime import datetime
from typing import Any

import structlog
from bson import ObjectId
from langchain_core.runnables import RunnableConfig

from app.agents.deps import Deps
from app.agents.matching.schemas import Assessment
from app.agents.matching.state import MatchingState
from app.core.errors import AppError
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.llm import pii
from app.llm.prompts import load_prompt
from app.llm.structured import call_structured
from app.models.job import Job
from app.models.match import Match, MatchBreakdown, MatchRequirement
from app.models.preferences import PreferencesContent
from app.models.profile import Profile
from app.services import filters, scoring
from app.services.learning_store import default_weights, weights_for
from app.services.ranking import rank_and_cap
from app.services.retrieval import retrieve_candidates as retrieve

log = structlog.get_logger(__name__)

ADJ_MIN, ADJ_MAX = -15, 10
MAX_WHY, MAX_GAPS, MAX_LINE = 3, 2, 120
# Fields kept per candidate in graph state (small enough to checkpoint).
JOB_FIELDS = {
    "id",
    "title",
    "company",
    "company_normalized",
    "company_info",
    "locations",
    "work_mode",
    "salary",
    "posted_at",
    "quality",
    "analysis",
    "source",
}


def _paste(state: MatchingState) -> bool:
    """Paste-a-job mode: score exactly the given jobs, keep failing filters, no bar or cap.
    Instant alerts (S70) also pass job_ids but keep the normal filters, bar and cap."""
    return bool(state.get("job_ids")) and state.get("paste", True)


def _uid(state: MatchingState) -> ObjectId:
    return ObjectId(state["user_id"])


def compact(job: Job) -> dict[str, Any]:
    return job.model_dump(mode="json", include=JOB_FIELDS, by_alias=False)


def _job(entry: dict[str, Any]) -> Job:
    data = dict(entry["job"])
    return Job.model_validate(
        {
            **data,
            "_id": data.pop("id"),
            "source_job_id": "",
            "url": "",
            "apply_url": "",
            "title_normalized": "",
        }
    )


def _profile(state: MatchingState) -> Profile:
    return Profile.model_validate(state["profile"])


def _prefs(state: MatchingState) -> PreferencesContent:
    return PreferencesContent.model_validate(state["prefs"])


# ---------------------------------------------------------------- nodes


async def load_context(state: MatchingState, deps: Deps) -> MatchingState:
    user_id = _uid(state)
    profile = await ProfileRepository(deps.db, deps.clock).get_current(user_id)
    if profile is None:
        raise AppError("profile_required", "Build your profile first", 409)
    prefs = await PreferencesRepository(deps.db, deps.clock).get(user_id)
    content = (
        PreferencesContent.model_validate(prefs.model_dump()) if prefs else PreferencesContent()
    )
    exclude = await MatchRepository(deps.db, deps.clock).excluded_job_ids(user_id)
    weights = await weights_for(deps.db, deps.clock, deps.settings, user_id)
    return {
        "profile": profile.model_dump(mode="json", by_alias=True),
        "prefs": content.model_dump(mode="json"),
        "weights": dict(weights.__dict__),
        "exclude_ids": [str(x) for x in exclude],
        "stats": {},
    }


async def retrieve_candidates(state: MatchingState, deps: Deps) -> MatchingState:
    jobs = JobRepository(deps.db, deps.clock)
    profile = Profile.model_validate(state["profile"])
    if profile.embedding is None:
        # Older profile versions may not have one yet; title recall still works.
        log.info("matching.no_profile_embedding", user_id=state["user_id"])
    stats = dict(state.get("stats") or {})
    if state.get("job_ids"):
        found = await jobs.get_many([ObjectId(j) for j in state["job_ids"] or []])
        cands = [
            {
                "job": compact(j),
                "similarity": scoring.cosine(profile.embedding, j.embedding)
                if profile.embedding and j.embedding
                else None,
            }
            for j in found
        ]
    else:
        retrieved = await retrieve(
            jobs,
            profile,
            _prefs(state),
            {ObjectId(x) for x in state.get("exclude_ids", [])},
            deps.clock.now(),
            deps.settings,
        )
        cands = [{"job": compact(c.job), "similarity": c.similarity} for c in retrieved]
    analyzed = [c for c in cands if c["job"].get("analysis")]  # type: ignore[union-attr]
    stats["candidates"] = len(cands)
    stats["not_analyzed"] = len(cands) - len(analyzed)
    return {"candidates": analyzed, "stats": stats}


def apply_hard_filters(state: MatchingState) -> MatchingState:
    prefs = _prefs(state)
    kept: list[dict[str, Any]] = []
    filtered: dict[str, int] = {}
    asked = _paste(state)  # paste-a-job: report failing filters, don't drop
    for c in state.get("candidates", []):
        result = filters.apply_all(_job(c), prefs)
        if not result.passed and not asked:
            for name, check in result.checks.items():
                if check.outcome == "fail":
                    filtered[name] = filtered.get(name, 0) + 1
            continue
        kept.append(
            {
                **c,
                "filters": {k: v.outcome for k, v in result.checks.items()},
                "filter_notes": {
                    k: v.reason
                    for k, v in result.checks.items()
                    if v.outcome in {"unknown", "fail"} and v.reason
                },
            }
        )
    stats = {**state.get("stats", {}), "filtered_out": filtered, "passed_filters": len(kept)}
    return {"candidates": kept, "stats": stats}


def score_deterministic(state: MatchingState, deps: Deps) -> MatchingState:
    profile = _profile(state)
    weights = (
        scoring.Weights(**state["weights"])
        if state.get("weights")
        else default_weights(deps.settings)
    )
    today = deps.clock.now().date()
    out = []
    for c in state.get("candidates", []):
        job = _job(c)
        assert job.analysis is not None
        base, breakdown, reqs = scoring.score_job(
            profile, job.analysis, c.get("similarity"), weights, today
        )
        out.append(
            {
                **c,
                "base": base,
                "breakdown": breakdown.as_dict(),
                "requirements": [r.model_dump() for r in reqs],
            }
        )
    return {"candidates": out}


def shortlist(state: MatchingState, deps: Deps) -> MatchingState:
    cands = sorted(state.get("candidates", []), key=lambda c: c["base"], reverse=True)
    if _paste(state):
        picked = cands
    else:
        threshold = _prefs(state).match_threshold
        margin = deps.settings.match_shortlist_margin
        picked = [c for c in cands if c["base"] >= threshold - margin][
            : deps.settings.match_shortlist_size
        ]
    return {"shortlist": picked, "stats": {**state.get("stats", {}), "shortlisted": len(picked)}}


def _profile_text(profile: Profile) -> str:
    """Compact, PII-scrubbed profile for the prompt, keeping item ids for evidence."""
    lines = [f"Headline: {profile.headline or ''}", f"Summary: {profile.summary or ''}"]
    lines.append(
        f"Level: {profile.seniority or 'unknown'}, {profile.years_experience:.0f} years; "
        f"domains: {', '.join(profile.domains) or 'unknown'}"
    )
    for e in profile.experiences:
        lines.append(f"[{e.id}] {e.title} at {e.company} ({e.start or '?'} to {e.end or 'now'})")
        lines.extend(f"  [{b.id}] {b.text}" for b in e.bullets)
    lines.append(
        "Skills: "
        + "; ".join(
            f"[{s.id}] {s.name} ({s.years_used:.0f}y, last {s.last_used or '?'})"
            for s in profile.skills
        )
    )
    text, _ = pii.scrub("\n".join(lines))
    return text


def clean_assessment(
    raw: Assessment, deterministic: list[dict[str, Any]], valid_ids: set[str]
) -> tuple[list[dict[str, Any]], list[str], list[str], int]:
    """Drop evidence ids the profile doesn't have; allow only partial→met upgrades with
    valid evidence; enforce copy limits; clamp the adjustment."""
    by_text = {r.text.strip().lower(): r for r in raw.requirements}
    reqs: list[dict[str, Any]] = []
    for det in deterministic:
        req = dict(det)
        llm = by_text.get(det["text"].strip().lower())
        if llm is not None and det["status"] == "partial" and llm.status == "met":
            evidence = [e for e in llm.evidence_ids if e in valid_ids]
            if evidence:
                req["status"] = "met"
                req["evidence_ids"] = list(dict.fromkeys([*det["evidence_ids"], *evidence]))
        req["evidence_ids"] = [e for e in req["evidence_ids"] if e in valid_ids]
        reqs.append(req)

    def lines(values: list[str], n: int) -> list[str]:
        out = []
        for v in values:
            v = " ".join(v.split())
            if v:
                out.append(v if len(v) <= MAX_LINE else v[: MAX_LINE - 1].rstrip() + "…")
        return out[:n]

    adjustment = max(ADJ_MIN, min(ADJ_MAX, int(raw.adjustment)))
    return reqs, lines(raw.why_fits, MAX_WHY), lines(raw.gaps, MAX_GAPS), adjustment


def fallback_explanations(
    requirements: list[dict[str, Any]], profile: Profile
) -> tuple[list[str], list[str]]:
    """Plain, deterministic lines when the LLM gave none (or failed)."""
    skills = {s.canonical: s for s in profile.skills}
    met = [r for r in requirements if r["status"] == "met" and r["kind"] == "must"]
    missing = [r for r in requirements if r["status"] == "missing"]
    why: list[str] = []
    if met:
        names = ", ".join(r["text"] for r in met[:3])
        years = max(
            (skills[r["canonical"]].years_used for r in met if r.get("canonical") in skills),
            default=0,
        )
        why.append(f"You have {len(met)} of the must-haves: {names}")
        if years >= 1:
            why[-1] += f" (up to {years:.0f} years)"
    partial = [r for r in requirements if r["status"] == "partial"]
    if partial:
        why.append(f"Related experience with {', '.join(r['text'] for r in partial[:2])}")
    gaps = []
    must_missing = [r for r in missing if r["kind"] == "must"]
    if must_missing:
        gaps.append(
            f"Asks for {', '.join(r['text'] for r in must_missing[:2])}, not on your profile"
        )
    elif missing:
        gaps.append(f"Nice to have: {', '.join(r['text'] for r in missing[:2])}")
    return why[:MAX_WHY], gaps[:MAX_GAPS]


async def llm_assess(state: MatchingState, config: RunnableConfig, deps: Deps) -> MatchingState:
    profile = _profile(state)
    profile_text = _profile_text(profile)
    valid_ids = profile.item_ids()
    sem = asyncio.Semaphore(max(1, deps.settings.match_assess_concurrency))
    failures = 0

    async def one(c: dict[str, Any]) -> dict[str, Any]:
        nonlocal failures
        job = _job(c)
        assert job.analysis is not None
        analysis = job.analysis.model_dump(
            include={
                "seniority",
                "min_years",
                "must_have_skills",
                "nice_to_have_skills",
                "domain",
                "responsibilities",
            }
        )
        prompt = load_prompt("matching/assess").render(
            profile=profile_text,
            title=job.title,
            company=job.company,
            analysis=json.dumps(analysis, default=str),
            requirements="\n".join(
                f"- {r['text']} ({r['kind']}): {r['status']}" for r in c["requirements"]
            ),
        )
        try:
            async with sem:
                raw = await call_structured(
                    deps.chat("reasoning"),
                    Assessment,
                    prompt,
                    metadata={
                        **deps.llm_metadata(dict(config), "llm_assess"),
                        "job_id": job.id_str,
                    },
                    callbacks=deps.callbacks,
                )
            reqs, why, gaps, adj = clean_assessment(raw, c["requirements"], valid_ids)
        except Exception as exc:  # the deterministic score stands on its own
            failures += 1
            log.warning("matching.assess_failed", job_id=job.id_str, error=str(exc)[:200])
            reqs, why, gaps, adj = c["requirements"], [], [], 0
        if not why:
            why, fallback_gaps = fallback_explanations(reqs, profile)
            gaps = gaps or fallback_gaps
        return {**c, "requirements": reqs, "why_fits": why, "gaps": gaps, "adjustment": adj}

    assessed = await asyncio.gather(*(one(c) for c in state.get("shortlist", [])))
    return {
        "shortlist": list(assessed),
        "stats": {**state.get("stats", {}), "assess_failed": failures},
    }


def finalize_scores(state: MatchingState, deps: Deps) -> MatchingState:
    penalty = deps.settings.match_stale_penalty
    out = []
    for c in state.get("shortlist", []):
        stale = bool(c["job"].get("quality", {}).get("is_stale"))
        score = scoring.finalize_score(
            c["base"], c.get("adjustment", 0), is_stale=stale, stale_penalty=penalty
        )
        breakdown = {
            **c["breakdown"],
            "llm_adjustment": c.get("adjustment", 0),
            "stale_penalty": penalty if stale else 0,
        }
        out.append({**c, "score": score, "breakdown": breakdown})
    return {"shortlist": out}


class _Ranked:
    def __init__(self, entry: dict[str, Any]) -> None:
        self.entry = entry
        self.score: int = entry["score"]
        posted = entry["job"].get("posted_at")
        self.posted_at = datetime.fromisoformat(posted) if posted else None


def rank_and_cap_node(state: MatchingState) -> MatchingState:
    items = state.get("shortlist", [])
    if _paste(state):
        ranked = sorted(items, key=lambda c: c["score"], reverse=True)
    else:
        prefs = _prefs(state)
        ranked = [
            r.entry
            for r in rank_and_cap(
                [_Ranked(c) for c in items], prefs.match_threshold, prefs.max_jobs_per_digest
            )
        ]
    return {"ranked": ranked, "stats": {**state.get("stats", {}), "passed_threshold": len(ranked)}}


async def persist_matches(
    state: MatchingState, config: RunnableConfig, deps: Deps
) -> MatchingState:
    repo = MatchRepository(deps.db, deps.clock)
    user_id = _uid(state)
    profile = _profile(state)
    run_id = (config.get("metadata") or {}).get("run_id")
    ids: list[str] = []
    for c in state.get("ranked", []):
        job = c["job"]
        match = await repo.upsert_scored(
            Match(
                user_id=user_id,
                job_id=ObjectId(job["id"]),
                profile_version=profile.version,
                score=c["score"],
                breakdown=MatchBreakdown.model_validate(c["breakdown"]),
                filters={
                    k: v
                    for k, v in c["filters"].items()
                    if v in {"pass", "unknown"} or (v == "fail" and _paste(state))
                },
                filter_notes=c.get("filter_notes", {}),
                why_fits=c.get("why_fits", []),
                gaps=c.get("gaps", []),
                requirements=[
                    MatchRequirement.model_validate(
                        {k: r[k] for k in ("text", "kind", "status", "evidence_ids")}
                    )
                    for r in c["requirements"]
                ],
                run_id=ObjectId(run_id) if run_id and ObjectId.is_valid(run_id) else None,
                job_posted_at=datetime.fromisoformat(job["posted_at"])
                if job.get("posted_at")
                else None,
            )
        )
        ids.append(match.id_str)
    stats = {**state.get("stats", {}), "persisted": len(ids)}
    return {"stats": stats, "output_ref": {"match_ids": ids}}
