"""Integration fixtures: a real MongoDB (Atlas Local), a fresh database per test, an app client."""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from pymongo import AsyncMongoClient

from app.config import Settings
from app.db.client import Db, create_client, database
from app.db.indexes import apply_indexes
from app.main import create_app
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def mongo_uri() -> Iterator[str]:
    uri = os.environ.get("MONGODB_TEST_URI")
    if uri:
        yield uri
        return
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    container = (
        DockerContainer("mongodb/mongodb-atlas-local:8.0")
        .with_exposed_ports(27017)
        .waiting_for(LogMessageWaitStrategy("Waiting for connections").with_startup_timeout(180))
    )
    with container:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(27017)
        uri = f"mongodb://{host}:{port}/?directConnection=true"
        _wait_for_search_service(uri)
        yield uri


def _wait_for_search_service(uri: str, max_wait: float = 180) -> None:
    """Atlas Local accepts connections before its search service (mongot) is up."""
    import time

    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    client: MongoClient[dict[str, object]] = MongoClient(uri, serverSelectionTimeoutMS=5000)
    deadline = time.monotonic() + max_wait
    try:
        while True:
            try:
                coll = client["jp_probe"]["probe"]
                coll.insert_one({"probe": 1})
                list(coll.list_search_indexes())
                return
            except PyMongoError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)
    finally:
        client.close()


@pytest.fixture
def db_name() -> str:
    return f"jp_test_{uuid.uuid4().hex[:12]}"


@pytest.fixture
def test_settings(mongo_uri: str, db_name: str) -> Settings:
    return make_settings(mongodb_uri=mongo_uri, mongodb_db=db_name)


@pytest.fixture
async def mongo_client(
    test_settings: Settings,
) -> AsyncIterator[AsyncMongoClient[dict[str, object]]]:
    client = create_client(test_settings)
    yield client
    await client.drop_database(test_settings.mongodb_db)
    await client.close()


@pytest.fixture
async def db(mongo_client: AsyncMongoClient[dict[str, object]], test_settings: Settings) -> Db:
    d = database(mongo_client, test_settings.mongodb_db)
    await apply_indexes(d)
    return d


@pytest.fixture
async def app_client(test_settings: Settings, db: Db) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(test_settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Origin": test_settings.app_base_url},
        ) as client:
            client.app = app  # type: ignore[attr-defined]
            yield client


async def wait_for_search_index(db: Db, collection: str, name: str, max_wait: float = 120) -> None:
    """Block until an Atlas search/vector index reports queryable."""
    async with asyncio.timeout(max_wait):
        while True:
            indexes = [ix async for ix in await db[collection].list_search_indexes(name)]
            if indexes and indexes[0].get("queryable"):
                return
            await asyncio.sleep(1)
