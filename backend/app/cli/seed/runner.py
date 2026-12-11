"""Applies seed fixtures. Later stories add documents, profiles, preferences and jobs."""

from typing import Any

from app.cli.seed import load
from app.config import Settings
from app.db.client import create_client, database
from app.db.indexes import apply_indexes, apply_vector_indexes
from app.db.repositories.users import UserRepository


async def run_seed(settings: Settings, target: str) -> dict[str, Any]:
    if target not in {"dev", "e2e"}:
        raise ValueError("target must be dev or e2e")
    client = create_client(settings)
    try:
        if target == "e2e":
            await client.drop_database(settings.mongodb_db)
        db = database(client, settings.mongodb_db)
        await apply_indexes(db)
        await apply_vector_indexes(db, settings)
        users = UserRepository(db)
        created = []
        for spec in load("users"):
            user, _ = await users.get_or_create(spec["email"], spec.get("timezone", "Asia/Kolkata"))
            extra = {k: v for k, v in spec.items() if k not in {"email"}}
            await users.set_fields(user.oid, extra)
            created.append(user.email)
        from app.cli.seed.extra import seed_extra

        await seed_extra(db, settings, target)
        return {"users": created}
    finally:
        await client.close()
