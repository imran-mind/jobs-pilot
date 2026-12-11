from typing import Annotated, Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, Response, status

from app.agents.tailoring.nodes import RESUME_BUCKET
from app.api.deps import ClockDep, CurrentUser, DbDep, RunnerDep, SettingsDep, rate_limit
from app.core.errors import NotFoundError
from app.db.files import make_file_store
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.base import to_object_id
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.schemas.tailored_resume import TailoredResumeOut
from app.services.tailored_resumes import TailoredResumeService

router = APIRouter(prefix="/matches", tags=["tailored resumes"])


def _service(
    db: DbDep, clock: ClockDep, runner: RunnerDep, settings: SettingsDep
) -> TailoredResumeService:
    key = settings.file_encryption_key
    return TailoredResumeService(
        matches=MatchRepository(db, clock),
        profiles=ProfileRepository(db, clock),
        resumes=TailoredResumeRepository(db, clock),
        runs=AgentRunRepository(db, clock),
        runner=runner,
        files=make_file_store(db, key.get_secret_value() if key else None, RESUME_BUCKET),
    )


ServiceDep = Annotated[TailoredResumeService, Depends(_service)]


def _match_id(match_id: str) -> ObjectId:
    oid = to_object_id(match_id)
    if oid is None:
        raise NotFoundError("match")
    return oid


@router.post(
    "/{match_id}/tailored-resume",
    response_model=TailoredResumeOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={200: {"model": TailoredResumeOut, "description": "Already ready or in progress"}},
    dependencies=[rate_limit("tailor")],
)
async def request_tailored_resume(
    match_id: str, user: CurrentUser, service: ServiceDep, response: Response
) -> TailoredResumeOut:
    """Generate on demand. 202 with `run_id` when a run starts; 200 with the existing resume
    when it is ready (or already being generated)."""
    doc, started = await service.request(user.oid, _match_id(match_id))
    if not started:
        response.status_code = status.HTTP_200_OK
    return TailoredResumeOut.from_doc(doc)


@router.get("/{match_id}/tailored-resume", response_model=TailoredResumeOut)
async def get_tailored_resume(
    match_id: str, user: CurrentUser, service: ServiceDep
) -> TailoredResumeOut:
    return TailoredResumeOut.from_doc(await service.view(user.oid, _match_id(match_id)))


@router.get(
    "/{match_id}/tailored-resume/file",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}, "application/octet-stream": {}}}},
)
async def download_tailored_resume(
    match_id: str,
    user: CurrentUser,
    service: ServiceDep,
    format: Annotated[Literal["pdf", "docx"], Query()] = "pdf",
) -> Response:
    data, media_type, filename = await service.file(user.oid, _match_id(match_id), format)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
