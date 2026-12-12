"""Digest graph nodes (docs/agents.md §7): the daily loop for one user and one date."""

from datetime import date, timedelta

import structlog
from bson import ObjectId
from langchain_core.runnables import RunnableConfig
from langgraph.types import Send

from app.agents.deps import Deps
from app.agents.digest.state import DigestState, TailorTask
from app.agents.matching.graph import run_matching as run_matching_graph
from app.agents.tailoring.graph import build_graph as build_tailoring
from app.auth.signing import LinkSigner
from app.core.errors import AppError
from app.db.repositories.digests import DigestRepository
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.db.repositories.users import UserRepository
from app.models.digest import Digest
from app.models.preferences import PreferencesContent
from app.models.user import User
from app.services import digest_email
from app.services.skill_insights import SkillInsightService

log = structlog.get_logger(__name__)


def _uid(state: DigestState) -> ObjectId:
    return ObjectId(state["user_id"])


async def _user(deps: Deps, state: DigestState) -> User:
    user = await UserRepository(deps.db, deps.clock).get(_uid(state))
    if user is None:
        raise AppError("user_not_found", "User not found", 404)
    return user


async def _prefs(deps: Deps, state: DigestState) -> PreferencesContent:
    prefs = await PreferencesRepository(deps.db, deps.clock).get(_uid(state))
    if prefs is None:
        raise AppError("preferences_required", "Save your preferences first", 409)
    return prefs


def _run_id(config: RunnableConfig) -> ObjectId | None:
    rid = (config.get("metadata") or {}).get("run_id")
    return ObjectId(rid) if rid and ObjectId.is_valid(rid) else None


def _links(deps: Deps, user: User) -> digest_email.LinkBuilder:
    signer = LinkSigner(deps.settings, deps.clock)
    return digest_email.LinkBuilder(deps.settings.app_base_url, signer, user.oid)


# ---------------------------------------------------------------- nodes


async def guard_idempotency(state: DigestState, config: RunnableConfig, deps: Deps) -> DigestState:
    """One digest per (user, local date). A finished row stops the run; a pending one resumes."""
    repo = DigestRepository(deps.db, deps.clock)
    row, created = await repo.claim(
        Digest(
            user_id=_uid(state),
            digest_date=state["digest_date"],
            scheduled_for=deps.clock.now(),
            run_id=_run_id(config),
        )
    )
    if not created and row.status != "pending":
        log.info("digest.already_done", user_id=state["user_id"], date=state["digest_date"])
        return {"skip": True, "digest_id": row.id_str, "status": "already_done"}
    return {"skip": False, "digest_id": row.id_str}


def after_guard(state: DigestState) -> str:
    return "finish" if state.get("skip") else "run_matching"


async def run_matching(state: DigestState, config: RunnableConfig, deps: Deps) -> DigestState:
    """The matching graph as a subgraph; keeps only new matches at or above the bar."""
    uid = _uid(state)
    prefs = await _prefs(deps, state)
    rid = _run_id(config)
    result = await run_matching_graph(deps, uid, run_id=str(rid) if rid else None)
    ids = [ObjectId(i) for i in (result.get("output_ref") or {}).get("match_ids", [])]
    matches = await MatchRepository(deps.db, deps.clock).get_many(uid, ids)
    keep = [
        m.id_str
        for m in matches
        if m.status == "new"
        and m.sent_in_digest_id is None
        and m.score >= prefs.match_threshold  # rule 5, checked again here
        and "fail" not in m.filters.values()  # rule 4: only pasted jobs can carry "fail"
    ][: prefs.max_jobs_per_digest]
    stats = result.get("stats") or {}
    return {
        "match_ids": keep,
        "jobs_checked": int(stats.get("candidates", 0)),
        "stats": {"matching": stats, "selected": len(keep)},
    }


async def check_empty_streak(state: DigestState, deps: Deps) -> DigestState:
    """Empty: no email (never pad). After N empty days in a row, one nudge per week."""
    users = UserRepository(deps.db, deps.clock)
    user = await _user(deps, state)
    if state.get("match_ids"):
        if user.empty_streak:
            await users.set_fields(user.oid, {"empty_streak": 0})
        return {}
    streak = user.empty_streak + 1
    await users.set_fields(user.oid, {"empty_streak": streak})
    repo = DigestRepository(deps.db, deps.clock)
    await repo.set_fields(
        user.oid,
        ObjectId(state["digest_id"]),
        status="skipped_empty",
        jobs_checked=state.get("jobs_checked", 0),
    )
    nudged = await maybe_nudge(deps, user, streak)
    return {
        "status": "skipped_empty",
        "stats": {**state.get("stats", {}), "empty_streak": streak, "nudged": nudged},
    }


async def maybe_nudge(deps: Deps, user: User, streak: int) -> bool:
    threshold = deps.settings.empty_streak_nudge
    if streak < threshold:
        return False
    now = deps.clock.now()
    if user.last_nudge_at is not None and now - user.last_nudge_at < timedelta(days=7):
        return False
    prefs = await PreferencesRepository(deps.db, deps.clock).get(user.oid)
    bar = prefs.match_threshold if prefs else 75
    email = digest_email.render_nudge(threshold=bar, days=streak, links=_links(deps, user))
    await deps.email.send(user.email, email.subject, email.html, email.text, email.headers)
    await UserRepository(deps.db, deps.clock).set_fields(user.oid, {"last_nudge_at": now})
    log.info("digest.nudge_sent", user_id=user.id_str, streak=streak)
    return True


def after_streak(state: DigestState) -> list[Send] | str:
    """Fan out tailoring for the top K (if enabled), else go straight to the email."""
    if state.get("status") == "skipped_empty":
        return "finish"
    top = state.get("tailor_targets") or []
    if not top:
        return "compose_email"
    return [Send("tailor_one", TailorTask(user_id=state["user_id"], match_id=m)) for m in top]


async def plan_tailoring(state: DigestState, deps: Deps) -> DigestState:
    if state.get("status") == "skipped_empty":
        return {}
    prefs = await _prefs(deps, state)
    if not prefs.tailored_resumes_enabled or prefs.tailor_top_k <= 0:
        return {"tailor_targets": []}
    return {"tailor_targets": state.get("match_ids", [])[: prefs.tailor_top_k]}


async def tailor_one(task: TailorTask, config: RunnableConfig, deps: Deps) -> DigestState:
    """One tailoring run. A failure never blocks the email (the link falls back to on-demand)."""
    uid, mid = ObjectId(task["user_id"]), ObjectId(task["match_id"])
    existing = await TailoredResumeRepository(deps.db, deps.clock).get_for_match(uid, mid)
    if existing is not None and existing.status in ("ready", "fallback"):
        return {"tailored": [task["match_id"]]}
    try:
        graph = build_tailoring(deps)
        await graph.ainvoke(
            {"user_id": task["user_id"], "match_id": task["match_id"]},
            config={
                "metadata": {**(config.get("metadata") or {}), "graph": "tailoring"},
                "callbacks": deps.callbacks,
            },
        )
    except Exception as exc:
        log.warning("digest.tailor_failed", match_id=task["match_id"], error=str(exc)[:200])
        await TailoredResumeRepository(deps.db, deps.clock).set_fields(
            uid, mid, status="failed", error=str(exc)[:300]
        )
        return {"tailor_failed": [task["match_id"]]}
    return {"tailored": [task["match_id"]]}


async def compose_email(state: DigestState, deps: Deps) -> DigestState:
    user = await _user(deps, state)
    prefs = await _prefs(deps, state)
    uid = user.oid
    matches = await MatchRepository(deps.db, deps.clock).get_many(
        uid, [ObjectId(m) for m in state.get("match_ids", [])]
    )
    jobs = {
        j.oid: j
        for j in await JobRepository(deps.db, deps.clock).get_many([m.job_id for m in matches])
    }
    resumes = TailoredResumeRepository(deps.db, deps.clock)
    links = _links(deps, user)
    items = []
    tailored = 0
    for m in matches:
        job = jobs.get(m.job_id)
        if job is None:
            continue
        doc = await resumes.get_for_match(uid, m.oid)
        ready = doc is not None and doc.status in ("ready", "fallback")
        tailored += ready
        items.append(digest_email.digest_job(m, job, ready, links))
    first_name = (user.name or "").split(" ")[0] or None
    day = date.fromisoformat(state["digest_date"])
    gaps: list[str] = []
    if day.weekday() == 0:  # Monday digest carries the weekly skill-gap insight (S69)
        insight = await SkillInsightService(deps.db, deps.clock).for_week(uid, user.timezone)
        gaps = [g.message for g in insight.gaps]
    email = digest_email.render_digest(
        first_name=first_name,
        day=day,
        jobs=items,
        jobs_checked=state.get("jobs_checked", 0),
        threshold=prefs.match_threshold,
        max_count=prefs.max_jobs_per_digest,
        tailored_count=tailored,
        links=links,
        skill_gaps=gaps,
    )
    return {
        "email": {
            "subject": email.subject,
            "html": email.html,
            "text": email.text,
            "headers": email.headers,
            "count": len(items),
        }
    }


async def send_email(state: DigestState, deps: Deps) -> DigestState:
    user = await _user(deps, state)
    e = state["email"]
    message_id = await deps.email.send(user.email, e["subject"], e["html"], e["text"], e["headers"])
    await DigestRepository(deps.db, deps.clock).set_fields(
        user.oid, ObjectId(state["digest_id"]), provider_message_id=message_id
    )
    return {}


async def mark_sent(state: DigestState, deps: Deps) -> DigestState:
    uid = _uid(state)
    prefs = await _prefs(deps, state)
    digest_id = ObjectId(state["digest_id"])
    ids = [ObjectId(m) for m in state.get("match_ids", [])]
    await MatchRepository(deps.db, deps.clock).mark_sent(uid, ids, digest_id)
    await DigestRepository(deps.db, deps.clock).set_fields(
        uid,
        digest_id,
        status="sent",
        sent_at=deps.clock.now(),
        match_ids=ids,
        jobs_checked=state.get("jobs_checked", 0),
        threshold=prefs.match_threshold,
    )
    return {"status": "sent"}


def finish(state: DigestState) -> DigestState:
    status = state.get("status") or "sent"
    return {
        "output_ref": {"digest_id": state.get("digest_id"), "status": status},
        "stats": {
            **state.get("stats", {}),
            "status": status,
            "sent": len(state.get("match_ids", [])) if status == "sent" else 0,
            "jobs_checked": state.get("jobs_checked", 0),
            "tailored": len(state.get("tailored", [])),
            "tailor_failed": len(state.get("tailor_failed", [])),
        },
    }
