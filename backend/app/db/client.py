"""MongoDB client lifecycle (PyMongo async API)."""

from datetime import UTC

from bson.codec_options import CodecOptions
from fastapi import Request
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.config import Settings

type Db = AsyncDatabase[dict[str, object]]


def create_client(settings: Settings) -> AsyncMongoClient[dict[str, object]]:
    return AsyncMongoClient(
        settings.mongodb_uri,
        tz_aware=True,
        tzinfo=UTC,
        serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
        appname="jobpilot",
    )


def database(client: AsyncMongoClient[dict[str, object]], name: str) -> Db:
    return client.get_database(name, codec_options=CodecOptions(tz_aware=True, tzinfo=UTC))


async def ping(db: Db) -> bool:
    try:
        await db.command("ping")
    except Exception:
        return False
    return True


def get_db(request: Request) -> Db:
    db: Db = request.app.state.db
    return db
