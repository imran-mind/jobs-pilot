"""Interface the API uses to (re)schedule a user's digest. The worker implements it (S48)."""

from typing import Protocol

from bson import ObjectId


class DigestScheduler(Protocol):
    async def schedule_user(self, user_id: ObjectId) -> None: ...

    async def unschedule_user(self, user_id: ObjectId) -> None: ...


class NoopScheduler:
    def __init__(self) -> None:
        self.scheduled: list[ObjectId] = []

    async def schedule_user(self, user_id: ObjectId) -> None:
        self.scheduled.append(user_id)

    async def unschedule_user(self, user_id: ObjectId) -> None:
        return None
