from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbDep, ProfileServiceDep
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.schemas.agent_runs import RunStarted
from app.schemas.profile import (
    ExperienceIn,
    ExperiencePatch,
    LinkedinUrlIn,
    LinkedinUrlOut,
    ProfileOut,
    ProfilePatch,
    ProfileVersionOut,
    ResolveIn,
    ResolveOut,
    SkillIn,
)
from app.services.documents import normalize_linkedin_url

router = APIRouter(prefix="/profile", tags=["profile"])


@router.post("/build", status_code=status.HTTP_202_ACCEPTED, response_model=RunStarted)
async def build_profile(user: CurrentUser, service: ProfileServiceDep) -> RunStarted:
    run = await service.build(user)
    return RunStarted(run_id=run.id_str)


@router.get("", response_model=ProfileOut)
async def get_profile(user: CurrentUser, service: ProfileServiceDep) -> ProfileOut:
    return await service.view(user)


@router.patch("", response_model=ProfileOut)
async def patch_profile(
    body: ProfilePatch, user: CurrentUser, service: ProfileServiceDep
) -> ProfileOut:
    return await service.patch(user, body)


@router.put("/linkedin-url", response_model=LinkedinUrlOut)
async def put_linkedin_url(
    body: LinkedinUrlIn, user: CurrentUser, db: DbDep, clock: ClockDep
) -> LinkedinUrlOut:
    """Stored for reference only. We never fetch LinkedIn (product rule 2)."""
    url = normalize_linkedin_url(body.url)
    await UserRepository(db, clock).set_fields(user.oid, {"linkedin_url": url})
    await ProfileRepository(db, clock).set_contact_field(user.oid, "linkedin_url", url)
    return LinkedinUrlOut(url=url)


@router.post("/experiences", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
async def add_experience(
    body: ExperienceIn, user: CurrentUser, service: ProfileServiceDep
) -> ProfileOut:
    return await service.add_experience(user, body)


@router.patch("/experiences/{exp_id}", response_model=ProfileOut)
async def edit_experience(
    exp_id: str, body: ExperiencePatch, user: CurrentUser, service: ProfileServiceDep
) -> ProfileOut:
    return await service.edit_experience(user, exp_id, body)


@router.delete("/experiences/{exp_id}", response_model=ProfileOut)
async def delete_experience(
    exp_id: str, user: CurrentUser, service: ProfileServiceDep
) -> ProfileOut:
    return await service.delete_experience(user, exp_id)


@router.post("/skills", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
async def add_skill(body: SkillIn, user: CurrentUser, service: ProfileServiceDep) -> ProfileOut:
    return await service.add_skill(user, body.name)


@router.patch("/skills/{skill_id}", response_model=ProfileOut)
async def edit_skill(
    skill_id: str, body: SkillIn, user: CurrentUser, service: ProfileServiceDep
) -> ProfileOut:
    return await service.edit_skill(user, skill_id, body.name)


@router.delete("/skills/{skill_id}", response_model=ProfileOut)
async def delete_skill(skill_id: str, user: CurrentUser, service: ProfileServiceDep) -> ProfileOut:
    return await service.delete_skill(user, skill_id)


@router.post("/conflicts/resolve", response_model=ResolveOut)
async def resolve_conflicts(
    body: ResolveIn, user: CurrentUser, service: ProfileServiceDep
) -> ResolveOut:
    run_id, version = await service.resolve(
        user, {r.conflict_id: r.value for r in body.resolutions}
    )
    return ResolveOut(run_id=run_id, version=version)


@router.get("/versions", response_model=list[ProfileVersionOut])
async def list_versions(user: CurrentUser, service: ProfileServiceDep) -> list[ProfileVersionOut]:
    return [ProfileVersionOut.model_validate(v) for v in await service.versions(user)]
