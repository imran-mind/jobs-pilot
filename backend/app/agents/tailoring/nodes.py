"""Tailoring graph nodes (docs/agents.md §6). Pure logic lives in app/services."""

import json
from typing import Any

import structlog
from bson import ObjectId
from langchain_core.runnables import RunnableConfig

from app.agents.deps import Deps
from app.agents.tailoring.schemas import (
    Judgement,
    RewriteOutput,
    TailoredResume,
)
from app.agents.tailoring.state import TailoringState
from app.core.errors import AppError, NotFoundError
from app.db.files import FileStore, make_file_store
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.llm import pii
from app.llm.models import model_id_for
from app.llm.prompts import load_prompt
from app.llm.structured import LlmOutputError, call_structured
from app.models.job import JDAnalysis
from app.models.profile import Profile
from app.models.tailored_resume import (
    Change,
    Grounding,
    ResumeFiles,
    TailoredResumeDoc,
)
from app.services import grounding, resume_render, scoring, tailoring

log = structlog.get_logger(__name__)

RESUME_BUCKET = "resumes"


def resume_files(deps: Deps) -> FileStore:
    key = deps.settings.file_encryption_key
    return make_file_store(deps.db, key.get_secret_value() if key else None, RESUME_BUCKET)


def _uid(state: TailoringState) -> ObjectId:
    return ObjectId(state["user_id"])


def _mid(state: TailoringState) -> ObjectId:
    return ObjectId(state["match_id"])


def _profile(state: TailoringState) -> Profile:
    return Profile.model_validate(state["profile"])


def _analysis(state: TailoringState) -> JDAnalysis:
    return JDAnalysis.model_validate(state["job"].get("analysis") or {})


def profile_text(profile: Profile) -> str:
    """Profile for the rewrite prompt: every citable item with its [id]; contact removed."""
    lines = [f"[headline] {profile.headline or ''}", f"[summary] {profile.summary or ''}"]
    for e in profile.experiences:
        lines.append(f"[{e.id}] {e.title} at {e.company} ({e.start or '?'} to {e.end or 'now'})")
        if e.skills:
            lines.append(f"  skills used: {', '.join(e.skills)}")
        lines.extend(f"  [{b.id}] {b.text}" for b in e.bullets)
    lines.append("Skills: " + "; ".join(f"[{s.id}] {s.name}" for s in profile.skills))
    for ed in profile.education:
        lines.append(f"[{ed.id}] {ed.degree or ''} {ed.institution}".strip())
    for c in profile.certifications:
        lines.append(f"[{c.id}] {c.name}")
    text, _ = pii.scrub("\n".join(lines))
    return text


# ---------------------------------------------------------------- nodes


async def load_inputs(state: TailoringState, deps: Deps) -> dict[str, Any]:
    uid, mid = _uid(state), _mid(state)
    match = await MatchRepository(deps.db, deps.clock).get(uid, mid)
    if match is None:
        raise NotFoundError("match")
    job = await JobRepository(deps.db, deps.clock).get(match.job_id)
    if job is None or job.analysis is None:
        raise AppError("job_not_ready", "This job hasn't been analysed yet", 409)
    profile = await ProfileRepository(deps.db, deps.clock).get_current(uid)
    if profile is None:
        raise AppError("profile_required", "Build your profile first", 409)
    repo = TailoredResumeRepository(deps.db, deps.clock)
    await repo.claim(
        TailoredResumeDoc(
            user_id=uid, match_id=mid, job_id=match.job_id, profile_version=profile.version
        )
    )
    return {
        "job_id": str(match.job_id),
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


async def select_evidence(state: TailoringState, deps: Deps) -> dict[str, Any]:
    profile = _profile(state)
    analysis = _analysis(state)
    items = [(b.id, b.text) for e in profile.experiences for b in e.bullets]
    items += [(s.id, s.name) for s in profile.skills]
    job_text = " ".join(
        [state["job"]["title"]]
        + [s.name for s in analysis.must_have_skills + analysis.nice_to_have_skills]
        + analysis.responsibilities
    )
    similarity: dict[str, float] = {}
    if items:
        try:
            vectors = await deps.embeddings.aembed_documents([job_text] + [t for _, t in items])
            job_vec = vectors[0]
            similarity = {
                item_id: scoring.cosine(job_vec, vec)
                for (item_id, _), vec in zip(items, vectors[1:], strict=True)
            }
        except Exception as exc:  # ranking still works on keywords alone
            log.warning("tailoring.embed_failed", error=str(exc)[:200])
    ranked = tailoring.select_evidence(profile, analysis, similarity)
    return {"evidence": [ev.__dict__ for ev in ranked]}


async def rewrite(state: TailoringState, config: RunnableConfig, deps: Deps) -> dict[str, Any]:
    profile = _profile(state)
    top = state.get("evidence", [])[: deps.settings.tailor_evidence_items]
    analysis = _analysis(state).model_dump(
        include={
            "seniority",
            "must_have_skills",
            "nice_to_have_skills",
            "domain",
            "responsibilities",
        }
    )
    prompt = load_prompt("tailoring/rewrite").render(
        profile=profile_text(profile),
        title=state["job"]["title"],
        company=state["job"]["company"],
        analysis=json.dumps(analysis, default=str),
        evidence="\n".join(f"- [{ev['id']}] {ev['text']}" for ev in top),
        issues="\n".join(f"- {i}" for i in state.get("issues", [])),
    )
    attempts = state.get("attempts", 0) + 1
    meta = {**deps.llm_metadata(dict(config), "rewrite"), "match_id": state["match_id"]}
    try:
        draft = await call_structured(
            deps.chat("rewrite"), RewriteOutput, prompt, metadata=meta, callbacks=deps.callbacks
        )
    except LlmOutputError:
        return {"attempts": attempts, "draft": None, "issues": ["The draft was not valid output"]}
    return {"attempts": attempts, "draft": draft.model_dump(mode="json")}


def _judge_lines(resume: TailoredResume) -> str:
    rows = [
        f"summary {n}: {line.text} (cites {', '.join(line.source_ids)})"
        for n, line in enumerate(resume.summary, 1)
    ]
    for e in resume.experiences:
        rows += [
            f"{e.experience_id} bullet {n}: {b.text} (cites {', '.join(b.source_ids)})"
            for n, b in enumerate(e.bullets, 1)
        ]
    return "\n".join(rows)


async def verify_grounding(
    state: TailoringState, config: RunnableConfig, deps: Deps
) -> dict[str, Any]:
    """Code checks first; the LLM judge runs only when they pass."""
    profile = _profile(state)
    if state.get("draft") is None:
        return {"passed": False, "tailored": None}
    draft = RewriteOutput.model_validate(state["draft"])
    unknown = tailoring.draft_unknown_experiences(profile, draft)
    resume = tailoring.assemble(profile, draft)
    issues = grounding.check_grounding(resume, profile, unknown)
    messages = [f"{i.where}: {i.message}" for i in issues]
    if not issues:
        texts = tailoring.source_texts(profile)
        cited = sorted(
            {i for line in resume.summary for i in line.source_ids}
            | {i for e in resume.experiences for b in e.bullets for i in b.source_ids}
        )
        prompt = load_prompt("tailoring/judge").render(
            lines=pii.scrub(_judge_lines(resume))[0],
            sources=pii.scrub("\n".join(f"[{i}] {texts[i]}" for i in cited if i in texts))[0],
        )
        meta = {
            **deps.llm_metadata(dict(config), "verify_grounding"),
            "match_id": state["match_id"],
        }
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
    passed = not messages
    if not passed:
        log.info("tailoring.grounding_failed", attempt=state.get("attempts"), issues=len(messages))
    return {
        "passed": passed,
        "issues": messages,
        "unknown_experiences": unknown,
        "tailored": resume.model_dump(mode="json") if passed else None,
    }


def route_after_verify(state: TailoringState, deps: Deps) -> str:
    if state.get("passed"):
        return "render_files"
    if state.get("attempts", 0) < deps.settings.tailor_max_attempts:
        return "rewrite"
    return "fallback_untailored"


def fallback_untailored(state: TailoringState) -> dict[str, Any]:
    """Never ship a guessed resume: the original, reordered only (status `fallback`)."""
    profile = _profile(state)
    evidence = [tailoring.Evidence(**ev) for ev in state.get("evidence", [])]
    resume = tailoring.untailored(profile, evidence)
    leftover = grounding.check_grounding(resume, profile)
    assert not leftover, f"untailored resume failed grounding: {leftover}"  # by construction
    return {"tailored": resume.model_dump(mode="json"), "status": "fallback"}


async def render_files(state: TailoringState, deps: Deps) -> dict[str, Any]:
    profile = _profile(state)
    resume = TailoredResume.model_validate(state["tailored"])
    html = resume_render.render_html(resume, profile.contact)
    pdf = resume_render.render_pdf(html)
    docx = resume_render.render_docx(resume, profile.contact)
    store = resume_files(deps)
    meta = {"user_id": state["user_id"], "match_id": state["match_id"]}
    stem = f"resume-{state['match_id']}"
    pdf_id = await store.put(pdf, f"{stem}.pdf", {**meta, "format": "pdf"})
    docx_id = await store.put(docx, f"{stem}.docx", {**meta, "format": "docx"})
    return {"files": {"pdf_gridfs_id": str(pdf_id), "docx_gridfs_id": str(docx_id)}}


def compute_diff(state: TailoringState) -> dict[str, Any]:
    resume = TailoredResume.model_validate(state["tailored"])
    return {"changes": tailoring.compute_diff(_profile(state), resume)}


async def save(state: TailoringState, deps: Deps) -> dict[str, Any]:
    uid, mid = _uid(state), _mid(state)
    repo = TailoredResumeRepository(deps.db, deps.clock)
    previous = await repo.get_for_match(uid, mid)
    status = state.get("status") or "ready"
    files = ResumeFiles.model_validate(state["files"])
    doc = await repo.set_fields(
        uid,
        mid,
        status=status,
        profile_version=state["profile_version"],
        content=TailoredResume.model_validate(state["tailored"]).model_dump(mode="python"),
        changes=[Change.model_validate(c).model_dump() for c in state.get("changes", [])],
        grounding=Grounding(
            passed=status == "ready",
            issues=state.get("issues", []) if status == "fallback" else [],
            attempts=state.get("attempts", 0),
        ).model_dump(),
        files=files.model_dump(),
        model=model_id_for("rewrite", deps.settings),
        error=None,
    )
    assert doc is not None
    if previous is not None:  # a re-generation replaces the old files
        store = resume_files(deps)
        for old in (previous.files.pdf_gridfs_id, previous.files.docx_gridfs_id):
            if old is not None and old not in (files.pdf_gridfs_id, files.docx_gridfs_id):
                await store.delete(old)
    return {
        "status": status,
        "output_ref": {"tailored_resume_id": doc.id_str, "status": status},
        "stats": {
            "attempts": state.get("attempts", 0),
            "status": status,
            "changes": len(state.get("changes", [])),
            "last_issues": len(state.get("issues", [])) if status == "fallback" else 0,
        },
    }
