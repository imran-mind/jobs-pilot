"""Per-user digest scheduling (S48).

Each active user's next run lives on the user document (`agent.next_run_at`, UTC), computed
with zoneinfo from their delivery time, timezone and frequency (app/services/digest_schedule).
The API process (activate, resume, preferences or timezone changes) and the worker share it
through MongoDB, so there is no in-memory schedule to keep in sync, and a Cloud Run restart
loses nothing. The worker's `digest_tick` (every minute) claims due users atomically and runs
their digest; a claim moves the user to their next slot first, so a crash never double-sends
(the digest itself is also idempotent per (user, digest_date)).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import structlog
from bson import ObjectId

from app.config import Settings
from app.core.clock import Clock
from app.db.client import Db
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.users import UserRepository
from app.models.preferences import PreferencesContent
from app.models.user import User
from app.services.digest_schedule import NextDigest, next_digest

log = structlog.get_logger(__name__)

# A run this late (worker was down) is skipped rather than sending yesterday's digest.
MISSED_AFTER = timedelta(hours=6)

CLEARED: dict[str, Any] = {
    "agent.next_run_at": None,
    "agent.next_digest_at": None,
    "agent.next_digest_date": None,
}


def slot_fields(nxt: NextDigest) -> dict[str, Any]:
    return {
        "agent.next_run_at": nxt.run_at,
        "agent.next_digest_at": nxt.deliver_at,
        "agent.next_digest_date": nxt.digest_date.isoformat(),
    }


@dataclass(frozen=True)
class DueDigest:
    user_id: ObjectId
    digest_date: str


class DbDigestScheduler:
    """Implements app.services.scheduler.DigestScheduler on top of the users collection."""

    def __init__(self, db: Db, clock: Clock, settings: Settings) -> None:
        self.users = UserRepository(db, clock)
        self.preferences = PreferencesRepository(db, clock)
        self.clock = clock
        self.settings = settings

    def _next(self, user: User, prefs: PreferencesContent, after: datetime) -> NextDigest:
        return next_digest(
            after,
            prefs.delivery_time,
            user.timezone,
            prefs.frequency,
            self.settings.digest_lead_minutes,
        )

    async def schedule_user(self, user_id: ObjectId) -> None:
        user = await self.users.get(user_id)
        prefs = await self.preferences.get(user_id)
        if user is None or prefs is None or user.agent.status != "active":
            await self.unschedule_user(user_id)
            return
        nxt = self._next(user, prefs, self.clock.now())
        await self.users.set_fields(user_id, slot_fields(nxt))
        log.info("digest.scheduled", user_id=str(user_id), run_at=nxt.run_at.isoformat())

    async def unschedule_user(self, user_id: ObjectId) -> None:
        await self.users.set_fields(user_id, CLEARED)

    async def resume_expired_pauses(self) -> int:
        """'Pause for a week' ends by itself."""
        resumed = 0
        for user in await self.users.expired_pauses(self.clock.now()):
            await self.users.set_fields(
                user.oid, {"agent.status": "active", "agent.paused_until": None}
            )
            await self.schedule_user(user.oid)
            resumed += 1
        return resumed

    async def reschedule_all(self) -> int:
        """On worker start: every active user gets a fresh slot; paused users get none."""
        await self.resume_expired_pauses()
        count = 0
        for user in await self.users.active_users():
            await self.schedule_user(user.oid)
            count += user.agent.status == "active"
        return count

    async def claim_due(self) -> list[DueDigest]:
        """Due users, each moved to their next slot. Returns the runs this worker owns."""
        now = self.clock.now()
        claimed: list[DueDigest] = []
        for user in await self.users.due_for_digest(now):
            prefs = await self.preferences.get(user.oid)
            run_at, digest_date = user.agent.next_run_at, user.agent.next_digest_date
            if prefs is None or run_at is None or digest_date is None:
                await self.unschedule_user(user.oid)
                continue
            nxt = self._next(user, prefs, max(now, run_at))
            if not await self.users.claim_digest_run(user.oid, run_at, slot_fields(nxt)):
                continue  # another worker took it
            if now - run_at > MISSED_AFTER:
                log.warning("digest.missed", user_id=user.id_str, digest_date=digest_date)
                continue
            claimed.append(DueDigest(user.oid, digest_date))
        return claimed
