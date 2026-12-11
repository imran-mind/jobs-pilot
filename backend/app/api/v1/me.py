from zoneinfo import available_timezones

from fastapi import APIRouter

from app.api.deps import ClockDep, CurrentUser, DbDep, SchedulerDep
from app.core.errors import AppError
from app.db.repositories.users import UserRepository
from app.models.user import User
from app.schemas.auth import AgentOut, MeOut, MePatch
from app.services.agent import is_forward

router = APIRouter(prefix="/me", tags=["me"])


def to_me(user: User) -> MeOut:
    return MeOut(
        id=user.id_str,
        email=user.email,
        name=user.name,
        timezone=user.timezone,
        onboarding_step=user.onboarding_step,
        agent=AgentOut(
            status=user.agent.status,
            paused_until=user.agent.paused_until,
            next_digest_at=user.agent.next_digest_at,
        ),
        plan=user.plan,
    )


@router.get("", response_model=MeOut)
async def get_me(user: CurrentUser) -> MeOut:
    return to_me(user)


@router.patch("", response_model=MeOut)
async def patch_me(
    body: MePatch, user: CurrentUser, db: DbDep, clock: ClockDep, scheduler: SchedulerDep
) -> MeOut:
    fields = body.model_dump(exclude_unset=True)
    step = fields.get("onboarding_step")
    if step is not None and not is_forward(user.onboarding_step, step):
        raise AppError("onboarding_backwards", "Onboarding can only move forward", 409)
    if "timezone" in fields and fields["timezone"] not in available_timezones():
        raise AppError("invalid_timezone", "Unknown timezone", 422)
    users = UserRepository(db, clock)
    updated = await users.set_fields(user.oid, fields) if fields else user
    if "timezone" in fields and user.agent.status == "active":
        await scheduler.schedule_user(user.oid)
        updated = await users.get(user.oid)
    return to_me(updated or user)
