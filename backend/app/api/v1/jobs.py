"""Score a job I found: POST /jobs/submit (S36)."""

from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends

from app.agents.score_job.graph import start_score_job
from app.api.deps import ClockDep, CurrentUser, DbDep, RunnerDep, rate_limit
from app.core.errors import AppError
from app.db.repositories.profiles import ProfileRepository
from app.schemas.agent_runs import RunStarted
from app.services.job_submit import SubmitJobIn, create_submitted_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


async def get_fetch_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient() as client:
        yield client


FetchClientDep = Annotated[httpx.AsyncClient, Depends(get_fetch_client)]


class SubmitJobOut(RunStarted):
    job_id: str


@router.post(
    "/submit",
    status_code=202,
    response_model=SubmitJobOut,
    dependencies=[rate_limit("submit_job")],
)
async def submit_job(
    body: SubmitJobIn,
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    runner: RunnerDep,
    client: FetchClientDep,
) -> SubmitJobOut:
    """Paste a URL or the description. LinkedIn URLs are never fetched: 422
    `paste_description_required` asks for the text. The run's `output_ref.match_id` is the
    match to open (scored whatever the match bar; failing hard filters are reported)."""
    if await ProfileRepository(db, clock).get_current(user.oid) is None:
        raise AppError("profile_required", "Build your profile first", 409)
    job = await create_submitted_job(db, clock, user.oid, body, client)
    run = await start_score_job(runner, user.oid, job.oid)
    return SubmitJobOut(run_id=run.id_str, job_id=job.id_str)
