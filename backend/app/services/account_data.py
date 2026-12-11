"""Export my data and delete my account (S59). Rule 7: delete means delete."""

from collections.abc import AsyncIterator

import structlog
from bson import ObjectId

from app.db.repositories.account_data import AccountDataRepository
from app.models.user import User
from app.services.scheduler import DigestScheduler

log = structlog.get_logger(__name__)


class AccountDataService:
    def __init__(self, repo: AccountDataRepository, scheduler: DigestScheduler) -> None:
        self.repo = repo
        self.scheduler = scheduler

    def export(self, user_id: ObjectId) -> AsyncIterator[str]:
        return self.repo.export(user_id)

    async def delete(self, user: User) -> None:
        await self.scheduler.unschedule_user(user.oid)
        counts = await self.repo.delete(user.oid, user.email)
        log.info("account.deleted", user_id=user.id_str, counts=counts)
