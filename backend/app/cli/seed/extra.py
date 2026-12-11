"""Hook for seed data added by later stories (jobs, boards, profiles)."""

from app.config import Settings
from app.db.client import Db


async def seed_extra(db: Db, settings: Settings, target: str) -> None:
    return None
