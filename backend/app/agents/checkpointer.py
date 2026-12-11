"""LangGraph MongoDB checkpointer.

`langgraph-checkpoint-mongodb` uses the sync PyMongo client (it runs it in a thread pool for the
async API), so it gets its own small client pointed at the same database as the app.
"""

from datetime import UTC

from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from app.config import Settings


def create_checkpointer(settings: Settings) -> tuple[MongoDBSaver, MongoClient[dict[str, object]]]:
    client: MongoClient[dict[str, object]] = MongoClient(
        settings.mongodb_uri,
        tz_aware=True,
        tzinfo=UTC,
        appname="jobpilot-checkpointer",
        serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
    )
    saver = MongoDBSaver(
        client,
        db_name=settings.mongodb_db,
        checkpoint_collection_name="checkpoints",
        writes_collection_name="checkpoint_writes",
    )
    return saver, client
