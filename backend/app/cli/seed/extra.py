"""Seed data added by later stories (boards now; profiles and matches later)."""

from app.config import Settings
from app.core.clock import SystemClock
from app.db.client import Db
from app.db.repositories.company_boards import CompanyBoardRepository


async def seed_extra(db: Db, settings: Settings, target: str) -> None:
    if target == "dev":
        # Real public ATS boards for local runs with network access. e2e uses JOB_SOURCES=fixtures.
        from app.cli.boards import load_seed

        repo = CompanyBoardRepository(db, SystemClock())
        for b in load_seed():
            await repo.add(b["provider"], b["token"], b["company"], b.get("regions", []))
