"""Outreach drafts graph (S68): cover letter + LinkedIn note, grounded like tailoring.

load_inputs → select_evidence (shared with tailoring) → draft → verify ─pass→ save
                                                        ▲         │ fail, attempts left
                                                        └─────────┘
                                                                  │ out of attempts → give_up
There is no untailored fallback for a letter: if it can't be grounded, nothing is shown.
"""

import json
from typing import Any

import structlog
from bson import ObjectId
from langchain_core.runnables import RunnableConfig

from app.agents.deps import Deps
from app.agents.outreach.state import OutreachState
from app.agents.tailoring.nodes import profile_text
from app.agents.tailoring.schemas import Judgement
from app.core.errors import AppError, NotFoundError
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.outreach import OutreachRepository
from app.db.repositories.profiles import ProfileRepository
from app.llm import pii
from app.llm.prompts import load_prompt
from app.llm.structured import LlmOutputError, call_structured
from app.models.job import JDAnalysis
from app.models.outreach import OutreachContent, OutreachDraftDoc
from app.models.profile import Profile
from app.services import outreach

log = structlog.get_logger(__name__)


def _ids(state: OutreachState) -> tuple[ObjectId, ObjectId]:
    return ObjectId(state["user_id"]), ObjectId(state["match_id"])


def _job_text(state: OutreachState) -> str:
    job = state["job"]
    return outreach.job_text(
        job["title"], job["company"], JDAnalysis.model_validate(job["analysis"])
    )


async def load_inputs(state: OutreachState, deps: Deps) -> dict[str, Any]:
    uid, mid = _ids(state)
    match = await MatchRepository(deps.db, deps.clock).get(uid, mid)
    if match is None:
        raise NotFoundError("match")
    job = await JobRepository(deps.db, deps.clock).get(match.job_id)
    if job is None or job.analysis is None:
        raise AppError("job_not_ready", "This job hasn't been analysed yet", 409)
    profile = await ProfileRepository(deps.db, deps.clock).get_current(uid)
    if profile is None:
        raise AppError("profile_required", "Build your profile first", 409)
    # The API claims the row first; a run started elsewhere (CLI, tests) claims it here.
    await OutreachRepository(deps.db, deps.clock).claim(
        OutreachDraftDoc(
            user_id=uid, match_id=mid, job_id=match.job_id, profile_version=profile.version
        )
    )
    return {
        "profile": profile.model_dump(mode="json", exclude={"embedding"}),
        "profile_version": profile.version,
        "job": {
            "title": job.title,
            "company": job.company,
            "analysis": job.analysis.model_dump(mode="json"),
        },
        "attempts": 0,
        "issues": [],
        "draft": None,
    }


async def draft(state: OutreachState, config: RunnableConfig, deps: Deps) -> dict[str, Any]:
    profile = Profile.model_validate(state["profile"])
    top = state.get("evidence", [])[: deps.settings.tailor_evidence_items]
    analysis = JDAnalysis.model_validate(state["job"]["analysis"]).model_dump(
        include={
            "seniority",
            "must_have_skills",
            "nice_to_have_skills",
            "domain",
            "responsibilities",
        }
    )
    prompt = load_prompt("outreach/draft").render(
        profile=profile_text(profile),
        title=state["job"]["title"],
        company=state["job"]["company"],
        analysis=json.dumps(analysis, default=str),
        evidence="\n".join(f"- [{ev['id']}] {ev['text']}" for ev in top),
        issues="\n".join(f"- {i}" for i in state.get("issues", [])),
    )
    attempts = state.get("attempts", 0) + 1
    meta = {**deps.llm_metadata(dict(config), "draft"), "match_id": state["match_id"]}
    try:
        out = await call_structured(
            deps.chat("rewrite"), OutreachContent, prompt, metadata=meta, callbacks=deps.callbacks
        )
    except LlmOutputError:
        return {"attempts": attempts, "draft": None, "issues": ["The draft was not valid output"]}
    return {"attempts": attempts, "draft": out.model_dump(mode="json")}


async def verify(state: OutreachState, config: RunnableConfig, deps: Deps) -> dict[str, Any]:
    """Code checks first (shared with tailoring), then the same LLM judge."""
    if state.get("draft") is None:
        return {"passed": False}
    profile = Profile.model_validate(state["profile"])
    content = OutreachContent.model_validate(state["draft"])
    job = _job_text(state)
    issues = outreach.check_outreach(content, profile, job)
    messages = [f"{i.where}: {i.message}" for i in issues]
    if not issues:
        texts = outreach.outreach_texts(profile, job)
        cited = sorted(
            {i for p in content.cover_letter for s in p.sentences for i in s.source_ids}
            | {i for s in content.linkedin_message for i in s.source_ids}
        )
        prompt = load_prompt("tailoring/judge").render(
            lines=pii.scrub(outreach.judge_lines(content))[0],
            sources=pii.scrub("\n".join(f"[{i}] {texts[i]}" for i in cited if i in texts))[0],
        )
        meta = {**deps.llm_metadata(dict(config), "verify"), "match_id": state["match_id"]}
        try:
            judgement = await call_structured(
                deps.chat("extraction"), Judgement, prompt, metadata=meta, callbacks=deps.callbacks
            )
            messages = [
                f"{u.line}: unsupported claim “{u.claim}”: {u.reason}"
                for u in judgement.unsupported
            ]
        except LlmOutputError:
            messages = ["The grounding judge could not check this draft"]
    if messages:
        log.info("outreach.grounding_failed", attempt=state.get("attempts"), issues=len(messages))
    return {"passed": not messages, "issues": messages}


def route_after_verify(state: OutreachState, deps: Deps) -> str:
    if state.get("passed"):
        return "save"
    if state.get("attempts", 0) < deps.settings.tailor_max_attempts:
        return "draft"
    return "give_up"


async def save(state: OutreachState, deps: Deps) -> dict[str, Any]:
    uid, mid = _ids(state)
    profile = Profile.model_validate(state["profile"])
    content = OutreachContent.model_validate(state["draft"])
    name = profile.contact.name if profile.contact else None
    doc = await OutreachRepository(deps.db, deps.clock).set_fields(
        uid,
        mid,
        status="ready",
        profile_version=state["profile_version"],
        content=content.model_dump(mode="python"),
        cover_letter=outreach.render_letter(content, state["job"]["company"], name),
        linkedin_message=outreach.message_text(content),
        attempts=state.get("attempts", 0),
        error=None,
    )
    assert doc is not None
    return {
        "output_ref": {"outreach_id": doc.id_str, "status": "ready"},
        "stats": {"attempts": state.get("attempts", 0), "status": "ready"},
    }


async def give_up(state: OutreachState, deps: Deps) -> dict[str, Any]:
    """Never show a draft that failed grounding (rule 1 applies to letters too)."""
    uid, mid = _ids(state)
    await OutreachRepository(deps.db, deps.clock).set_fields(
        uid,
        mid,
        status="failed",
        content=None,
        cover_letter=None,
        linkedin_message=None,
        attempts=state.get("attempts", 0),
        error="We couldn't write drafts that stick to your profile for this job.",
    )
    return {
        "output_ref": {"status": "failed"},
        "stats": {
            "attempts": state.get("attempts", 0),
            "status": "failed",
            "last_issues": len(state.get("issues", [])),
        },
    }
