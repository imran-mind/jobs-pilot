"""Agent lifecycle: activate, pause, resume."""

from datetime import timedelta

from app.core.clock import Clock
from app.core.errors import AppError
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.users import UserRepository
from app.models.user import User
from app.services.scheduler import DigestScheduler

STEP_ORDER = ["upload", "profile", "preferences", "done"]


class AgentService:
    def __init__(
        self,
        users: UserRepository,
        profiles: ProfileRepository,
        preferences: PreferencesRepository,
        scheduler: DigestScheduler,
        clock: Clock,
    ) -> None:
        self.users = users
        self.profiles = profiles
        self.preferences = preferences
        self.scheduler = scheduler
        self.clock = clock

    async def activate(self, user: User) -> User:
        profile = await self.profiles.get_current(user.oid)
        if profile is None:
            raise AppError("profile_required", "Build your profile first", 409)
        if profile.conflicts:
            raise AppError(
                "conflicts_open", "Confirm the open questions on your profile first", 409
            )
        if await self.preferences.get(user.oid) is None:
            raise AppError("preferences_required", "Save your preferences first", 409)
        now = self.clock.now()
        await self.users.set_fields(
            user.oid,
            {
                "agent.status": "active",
                "agent.paused_until": None,
                "agent.activated_at": user.agent.activated_at or now,
                "onboarding_step": "done",
            },
        )
        await self.scheduler.schedule_user(user.oid)
        updated = await self.users.get(user.oid)
        assert updated is not None
        return updated

    async def pause(self, user: User, days: int | None) -> User:
        if user.agent.status == "draft":
            raise AppError("agent_not_active", "Start your agent first", 409)
        until = self.clock.now() + timedelta(days=days) if days else None
        await self.users.set_fields(
            user.oid, {"agent.status": "paused", "agent.paused_until": until}
        )
        await self.scheduler.unschedule_user(user.oid)
        updated = await self.users.get(user.oid)
        assert updated is not None
        return updated

    async def resume(self, user: User) -> User:
        if user.agent.status == "draft":
            raise AppError("agent_not_active", "Start your agent first", 409)
        await self.users.set_fields(
            user.oid, {"agent.status": "active", "agent.paused_until": None}
        )
        await self.scheduler.schedule_user(user.oid)
        updated = await self.users.get(user.oid)
        assert updated is not None
        return updated


def is_forward(current: str, new: str) -> bool:
    return STEP_ORDER.index(new) >= STEP_ORDER.index(current)
