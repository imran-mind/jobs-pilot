"""Profile ingestion nodes: (state, config, deps) -> partial state. See docs/agents.md §3."""

from typing import Any

from bson import ObjectId
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.agents.deps import Deps
from app.agents.profile_ingestion.schemas import ParsedDocument, ParsedExperience, SameRole
from app.agents.profile_ingestion.state import ProfileIngestionState
from app.core.errors import AppError
from app.db.files import make_file_store
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.llm.prompts import load_prompt
from app.llm.structured import call_structured
from app.models.document import ParseSummary
from app.models.profile import ProfileContent
from app.parsing import extract_text as extract_document_text
from app.services import profile_merge

# Shown in the UI while the run is going (agent_runs.step -> text).
STEP_TEXT = {
    "extract_text": "Reading your resume",
    "extract_structured_resume": "Reading your resume",
    "extract_structured_linkedin": "Reading your LinkedIn",
    "merge_sources": "Merging with LinkedIn",
    "compute_skill_evidence": "Finding your skills",
    "detect_conflicts": "Checking for differences",
    "await_user": "Waiting for you",
    "apply_resolutions": "Applying your choices",
    "embed_profile": "Saving your profile",
    "save_version": "Saving your profile",
}


def _uid(state: ProfileIngestionState) -> ObjectId:
    return ObjectId(state["user_id"])


async def extract_text(state: ProfileIngestionState, deps: Deps) -> ProfileIngestionState:
    repo = DocumentRepository(deps.db, deps.clock)
    files = make_file_store(deps.db, _key(deps))
    user_id = _uid(state)
    out: ProfileIngestionState = {"linkedin_text": None}
    for field, doc_field in (
        ("resume_text", "resume_doc_id"),
        ("linkedin_text", "linkedin_doc_id"),
    ):
        doc_id = state.get(doc_field)
        if not doc_id:
            continue
        doc = await repo.get(user_id, ObjectId(str(doc_id)))
        if doc is None:
            raise AppError(
                "document_missing", "The uploaded document is gone. Please upload it again."
            )
        try:
            text = doc.text or await extract_document_text(
                await files.get(doc.gridfs_id),
                doc.mime_type,
                time_limit=deps.settings.parse_timeout_seconds,
                max_pages=deps.settings.max_pdf_pages,
                max_uncompressed=deps.settings.max_docx_uncompressed_bytes,
            )
        except AppError as exc:
            await repo.update(user_id, doc.oid, parse_status="failed", parse_error=exc.message)
            raise
        await repo.update(user_id, doc.oid, text=text)
        out[field] = text  # type: ignore[literal-required]
    return out


def _key(deps: Deps) -> str | None:
    key = deps.settings.file_encryption_key
    return key.get_secret_value() if key else None


async def _extract(
    text: str, kind_label: str, deps: Deps, config: RunnableConfig, node: str
) -> dict[str, Any]:
    prompt = load_prompt("profile_ingestion/extract").render(kind_label=kind_label, text=text)
    parsed = await call_structured(
        deps.chat("extraction"),
        ParsedDocument,
        prompt,
        metadata=deps.llm_metadata(dict(config), node),
        callbacks=deps.callbacks,
    )
    return _clean_parsed(parsed).model_dump(mode="json")


def _clean_parsed(doc: ParsedDocument) -> ParsedDocument:
    for exp in doc.experiences:
        exp.company = exp.company.strip()
        exp.title = exp.title.strip()
        exp.start = profile_merge.clean_date(exp.start)
        exp.end = profile_merge.clean_date(exp.end)
        exp.bullets = [" ".join(b.split()) for b in exp.bullets if b and b.strip()]
        exp.skills = [s.strip() for s in exp.skills if s and s.strip()]
    doc.skills = [s.strip() for s in doc.skills if s and s.strip()]
    return doc


async def extract_structured_resume(
    state: ProfileIngestionState, config: RunnableConfig, deps: Deps
) -> ProfileIngestionState:
    parsed = await _extract(
        state["resume_text"], "resume", deps, config, "extract_structured_resume"
    )
    return {"resume_parsed": parsed}


async def extract_structured_linkedin(
    state: ProfileIngestionState, config: RunnableConfig, deps: Deps
) -> ProfileIngestionState:
    text = state.get("linkedin_text")
    if not text:
        return {"linkedin_parsed": None}
    parsed = await _extract(
        text, "LinkedIn profile export", deps, config, "extract_structured_linkedin"
    )
    return {"linkedin_parsed": parsed}


async def merge_sources(
    state: ProfileIngestionState, config: RunnableConfig, deps: Deps
) -> ProfileIngestionState:
    resume = ParsedDocument.model_validate(state["resume_parsed"])
    li_raw = state.get("linkedin_parsed")
    linkedin = ParsedDocument.model_validate(li_raw) if li_raw else None

    async def judge(a: ParsedExperience, b: ParsedExperience) -> bool:
        prompt = load_prompt("profile_ingestion/same_role").render(
            a=f"{a.title} at {a.company} ({a.start} to {a.end or 'present'})",
            b=f"{b.title} at {b.company} ({b.start} to {b.end or 'present'})",
        )
        out = await call_structured(
            deps.chat("extraction"),
            SameRole,
            prompt,
            metadata=deps.llm_metadata(dict(config), "merge_sources"),
            callbacks=deps.callbacks,
        )
        return out.verdict == "same"

    content = await profile_merge.merge_sources(resume, linkedin, deps.clock.now().date(), judge)
    if state.get("linkedin_url"):
        content.contact.linkedin_url = state["linkedin_url"]
    return {"draft": content.model_dump(mode="json")}


async def compute_skill_evidence(state: ProfileIngestionState, deps: Deps) -> ProfileIngestionState:
    content = ProfileContent.model_validate(state["draft"])
    resume = ParsedDocument.model_validate(state["resume_parsed"])
    li = state.get("linkedin_parsed") or {}
    listed = list(dict.fromkeys([*resume.skills, *li.get("skills", [])]))
    content = profile_merge.finalize(content, deps.clock.now().date(), extra_skills=listed)
    return {"draft": content.model_dump(mode="json")}


async def detect_conflicts(state: ProfileIngestionState, deps: Deps) -> ProfileIngestionState:
    content = ProfileContent.model_validate(state["draft"])
    await _mark_documents_parsed(state, deps, content)
    return {
        "stats": {
            "roles": len(content.experiences),
            "skills": len(content.skills),
            "conflicts": len(content.conflicts),
        }
    }


async def _mark_documents_parsed(
    state: ProfileIngestionState, deps: Deps, content: ProfileContent
) -> None:
    repo = DocumentRepository(deps.db, deps.clock)
    user_id = _uid(state)
    summaries = {
        "resume_doc_id": state.get("resume_parsed") or {},
        "linkedin_doc_id": state.get("linkedin_parsed") or {},
    }
    for field, parsed in summaries.items():
        doc_id = state.get(field)
        if not doc_id or not parsed:
            continue
        doc = ParsedDocument.model_validate(parsed)
        skills = {s for e in doc.experiences for s in e.skills} | set(doc.skills)
        await repo.update(
            user_id,
            ObjectId(str(doc_id)),
            parse_status="parsed",
            parse_error=None,
            parse_summary=ParseSummary(roles=len(doc.experiences), skills=len(skills)).model_dump(),
        )


def has_conflicts(state: ProfileIngestionState) -> str:
    return "await_user" if state["draft"].get("conflicts") else "embed_profile"


async def await_user(state: ProfileIngestionState) -> ProfileIngestionState:
    resolutions = interrupt({"conflicts": state["draft"]["conflicts"], "draft": state["draft"]})
    return {"resolutions": dict(resolutions or {})}


async def apply_resolutions(state: ProfileIngestionState) -> ProfileIngestionState:
    content = ProfileContent.model_validate(state["draft"])
    content = profile_merge.apply_resolutions(content, state.get("resolutions", {}))
    return {"draft": content.model_dump(mode="json")}


async def embed_profile(state: ProfileIngestionState, deps: Deps) -> ProfileIngestionState:
    content = ProfileContent.model_validate(state["draft"])
    return {"embedding": await deps.embeddings.aembed_query(profile_merge.embedding_text(content))}


async def save_version(state: ProfileIngestionState, deps: Deps) -> ProfileIngestionState:
    content = ProfileContent.model_validate(state["draft"])
    profile = await ProfileRepository(deps.db, deps.clock).save_new_version(
        _uid(state), content, "Built from your documents", state.get("embedding")
    )
    users = UserRepository(deps.db, deps.clock)
    user = await users.get(_uid(state))
    if user and user.onboarding_step == "upload":
        await users.set_fields(user.oid, {"onboarding_step": "profile"})
    stats = dict(state.get("stats") or {})
    stats.update(
        {
            "version": profile.version,
            "roles": len(content.experiences),
            "skills": len(content.skills),
        }
    )
    return {
        "version": profile.version,
        "stats": stats,
        "output_ref": {"profile_version": profile.version},
    }
