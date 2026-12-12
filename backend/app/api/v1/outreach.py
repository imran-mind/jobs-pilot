"""Cover letter and LinkedIn message drafts for one match (S68). We draft; the user sends."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import ClockDep, CurrentUser, DbDep, RunnerDep, rate_limit
from app.api.v1.matches import match_oid
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.outreach import OutreachRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.schemas.outreach import OutreachOut
from app.services.outreach_drafts import OutreachService

router = APIRouter(prefix="/matches", tags=["outreach"])


def _service(db: DbDep, clock: ClockDep, runner: RunnerDep) -> OutreachService:
    return OutreachService(
        matches=MatchRepository(db, clock),
        profiles=ProfileRepository(db, clock),
        prefs=PreferencesRepository(db, clock),
        drafts=OutreachRepository(db, clock),
        runs=AgentRunRepository(db, clock),
        runner=runner,
    )


ServiceDep = Annotated[OutreachService, Depends(_service)]


@router.post(
    "/{match_id}/outreach",
    response_model=OutreachOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={200: {"model": OutreachOut, "description": "Already ready or in progress"}},
    dependencies=[rate_limit("outreach")],
)
async def request_outreach(
    match_id: str, user: CurrentUser, service: ServiceDep, response: Response
) -> OutreachOut:
    """Draft a cover letter and a LinkedIn note. 202 with `run_id` when a run starts; 200 when
    a draft for the current profile is ready or in progress. 409 `outreach_disabled` when the
    preference is off."""
    doc, started = await service.request(user.oid, match_oid(match_id))
    if not started:
        response.status_code = status.HTTP_200_OK
    return OutreachOut.from_doc(doc)


@router.get("/{match_id}/outreach", response_model=OutreachOut)
async def get_outreach(match_id: str, user: CurrentUser, service: ServiceDep) -> OutreachOut:
    """`pending` / `ready` / `failed`. A failed draft has no text: it never passed grounding."""
    return OutreachOut.from_doc(await service.view(user.oid, match_oid(match_id)))
