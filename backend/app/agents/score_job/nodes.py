"""Paste-a-job (S36): analyse + embed one user-submitted job, then score it for the user.

Unlike the daily run, the match is kept whatever its score, and a job outside the user's
hard filters is still scored with the failing filter reported, because the user asked
about this exact job. These matches are never put into a digest.
"""

from typing import Any

from bson import ObjectId
from langchain_core.runnables import RunnableConfig

from app.agents.deps import Deps
from app.agents.job_analysis.graph import build_graph as build_analysis_graph
from app.agents.job_analysis.nodes import initial_state, is_current
from app.agents.matching.graph import run_matching
from app.agents.score_job.state import ScoreJobState
from app.core.errors import AppError
from app.db.repositories.jobs import JobRepository
from app.services.job_pipeline import embed_jobs


async def _job(deps: Deps, state: ScoreJobState) -> Any:
    job = await JobRepository(deps.db, deps.clock).get(ObjectId(state["job_id"]))
    if job is None or job.submitted_by != ObjectId(state["user_id"]):
        raise AppError("job_not_found", "This job is no longer available", 404)
    return job


async def analyze(state: ScoreJobState, config: RunnableConfig, deps: Deps) -> ScoreJobState:
    job = await _job(deps, state)
    if not is_current(job):
        meta = {**(config.get("metadata") or {}), "graph": "job_analysis", "job_id": job.id_str}
        await build_analysis_graph(deps).ainvoke(
            initial_state(job), config={"metadata": meta, "callbacks": config.get("callbacks")}
        )
    return {}


async def embed(state: ScoreJobState, deps: Deps) -> ScoreJobState:
    job = await _job(deps, state)
    if job.embedding is None:
        await embed_jobs(deps, [job])
    return {}


async def score(state: ScoreJobState, config: RunnableConfig, deps: Deps) -> ScoreJobState:
    run_id = (config.get("metadata") or {}).get("run_id")
    result = await run_matching(
        deps, ObjectId(state["user_id"]), [ObjectId(state["job_id"])], run_id=run_id
    )
    ids = (result.get("output_ref") or {}).get("match_ids") or []
    if not ids:
        raise AppError("job_not_scored", "We couldn't score this job. Please try again.", 422)
    return {
        "match_id": ids[0],
        "stats": result.get("stats", {}),
        "output_ref": {"job_id": state["job_id"], "match_id": ids[0]},
    }
