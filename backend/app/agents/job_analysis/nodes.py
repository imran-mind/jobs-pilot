"""Job analysis nodes (docs/agents.md §4). Shared by all users, cached by content hash."""

from bson import ObjectId
from langchain_core.runnables import RunnableConfig

from app.agents.deps import Deps
from app.agents.job_analysis.schemas import JDExtraction
from app.agents.job_analysis.state import JobAnalysisState
from app.db.repositories.jobs import JobRepository
from app.llm import pii
from app.llm.models import model_id_for
from app.llm.prompts import load_prompt
from app.llm.structured import call_structured
from app.models.job import ANALYSIS_SCHEMA_VERSION, JDAnalysis, Job, Money, SkillRef
from app.services import skills

MAX_CHARS = 12_000


def is_current(job: Job) -> bool:
    """Skip when the analysis schema is current and the content hasn't changed."""
    a = job.analysis
    return (
        a is not None
        and a.schema_version >= ANALYSIS_SCHEMA_VERSION
        and a.content_hash == job.content_hash
    )


def clean_description(state: JobAnalysisState) -> JobAnalysisState:
    text = " ".join((state.get("description") or "").split(" "))
    text, _ = pii.scrub(text)  # recruiter emails/phones are not needed for analysis
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit(" ", 1)[0] + " …"
    return {"text": text}


async def analyze_jd(
    state: JobAnalysisState, config: RunnableConfig, deps: Deps
) -> JobAnalysisState:
    prompt = load_prompt("job_analysis/analyze").render(
        title=state.get("title", ""),
        company=state.get("company", ""),
        location=state.get("location", ""),
        text=state["text"],
    )
    out = await call_structured(
        deps.chat("extraction"),
        JDExtraction,
        prompt,
        metadata=deps.llm_metadata(dict(config), "analyze_jd"),
        callbacks=deps.callbacks,
    )
    return {"extraction": out.model_dump()}


def _refs(names: list[str], exclude: set[str] | None = None) -> list[SkillRef]:
    seen: set[str] = set(exclude or set())
    out: list[SkillRef] = []
    for raw in names:
        name = raw.strip()
        if not name:
            continue
        canonical = skills.canonicalize(name)
        if canonical in seen:
            continue
        seen.add(canonical)
        out.append(SkillRef(name=skills.display_name(name), canonical=canonical))
    return out


def normalize_skills(state: JobAnalysisState, deps: Deps) -> JobAnalysisState:
    ex = JDExtraction.model_validate(state["extraction"])
    must = _refs(ex.must_have_skills)
    nice = _refs(ex.nice_to_have_skills, exclude={s.canonical for s in must})
    analysis = JDAnalysis(
        seniority=ex.seniority,
        min_years=ex.min_years,
        must_have_skills=must,
        nice_to_have_skills=nice,
        domain=[d.strip().lower() for d in ex.domain if d.strip()],
        responsibilities=[r.strip() for r in ex.responsibilities if r.strip()][:6],
        work_mode=ex.work_mode,
        visa_sponsorship=ex.visa_sponsorship,
        salary=Money(**ex.salary.model_dump()) if ex.salary else None,
        model=model_id_for("extraction", deps.settings),
        analyzed_at=deps.clock.now(),
        content_hash=state.get("content_hash"),
    )
    return {"analysis": analysis.model_dump(mode="json")}


async def save(state: JobAnalysisState, deps: Deps) -> JobAnalysisState:
    analysis = JDAnalysis.model_validate(state["analysis"])
    await JobRepository(deps.db, deps.clock).set_analysis(ObjectId(state["job_id"]), analysis)
    return {}


def initial_state(job: Job) -> JobAnalysisState:
    return {
        "job_id": job.id_str,
        "title": job.title,
        "company": job.company,
        "location": "; ".join(loc.raw for loc in job.locations) or job.work_mode,
        "content_hash": job.content_hash,
        "description": job.description_text,
    }
