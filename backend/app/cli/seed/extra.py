"""Seed data added by later stories (boards now; profiles and matches later)."""

import importlib

from app.config import Settings
from app.core.clock import SystemClock
from app.db.client import Db
from app.db.repositories.company_boards import CompanyBoardRepository


async def seed_extra(db: Db, settings: Settings, target: str) -> None:
    if target == "e2e":
        for email in DIGEST_USERS:
            await seed_digest_user(db, settings, email)
    if target == "dev":
        # Real public ATS boards for local runs with network access. e2e uses JOB_SOURCES=fixtures.
        from app.cli.boards import load_seed

        repo = CompanyBoardRepository(db, SystemClock())
        for b in load_seed():
            await repo.add(b["provider"], b["token"], b["company"], b.get("regions", []))


# Active, onboarded users; one per spec and Playwright project, because a digest (and the
# matching it runs) happens once per user per day, so specs and projects cannot share.
DIGEST_USERS = (
    "digest.ravi@example.com",
    "digest.mobile.ravi@example.com",
    "matches.ravi@example.com",
    "matches.mobile.ravi@example.com",
    "tailor.ravi@example.com",
    "paste.ravi@example.com",
    "privacy.ravi@example.com",
    "learn.ravi@example.com",
    "tracker.ravi@example.com",
    "outreach.ravi@example.com",
    "insights.ravi@example.com",
)


async def seed_digest_user(db: Db, settings: Settings, email: str) -> None:
    """e2e only: an onboarded, active Ravi whose digest can run straight away."""
    from app.db.repositories.preferences import PreferencesRepository
    from app.db.repositories.profiles import ProfileRepository
    from app.db.repositories.users import UserRepository
    from app.llm.models import get_embeddings
    from app.models.preferences import PreferencesContent
    from app.services import profile_merge
    from app.services.locations import normalize_location

    clock = SystemClock()
    users = UserRepository(db, clock)
    user, _ = await users.get_or_create(email, "Asia/Kolkata")
    await users.set_fields(
        user.oid,
        {"name": "Ravi Menon", "onboarding_step": "done", "agent.status": "active"},
    )
    # e2e runs from the repo checkout; imported dynamically so the app package never
    # depends on tests statically (and mypy does not type-check them).
    helpers = importlib.import_module("tests.helpers")
    content = await helpers.ravi_profile_content()
    content.conflicts = []
    emb = await get_embeddings(settings).aembed_query(profile_merge.embedding_text(content))
    await ProfileRepository(db, clock).save_new_version(user.oid, content, "seed", emb)
    await PreferencesRepository(db, clock).upsert(
        user.oid,
        PreferencesContent.model_validate(
            {
                "target_titles": ["Senior Backend Engineer"],
                "locations": [normalize_location("Bangalore"), normalize_location("Remote India")],
                "match_threshold": 60,
                "max_jobs_per_digest": 5,
                "tailor_top_k": 1,
            }
        ),
    )
