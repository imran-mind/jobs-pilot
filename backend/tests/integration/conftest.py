"""Integration fixtures: a real MongoDB (Atlas Local), a fresh database per test, an app client."""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import TYPE_CHECKING

import httpx
import pytest
from pymongo import AsyncMongoClient

if TYPE_CHECKING:
    from testcontainers.core.container import DockerContainer

from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db, create_client, database
from app.db.indexes import apply_indexes
from app.email.base import FakeEmailSender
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
        _wait_until_healthy(container)
        _wait_for_search_service(uri)
        yield uri


def _wait_until_healthy(container: "DockerContainer", max_wait: float = 180) -> None:
    """Atlas Local restarts mongod once after first boot; its own healthcheck knows when done."""
    import time

    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        code, _ = container.exec(["/usr/local/bin/runner", "healthcheck"])
        if code == 0:
            return
        time.sleep(1)
    raise TimeoutError("Atlas Local container did not become healthy")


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
def fake_email() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
async def app_client(
    test_settings: Settings, db: Db, clock: FixedClock, fake_email: FakeEmailSender
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(test_settings, clock=clock, email=fake_email)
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


RAVI = "ravi.menon@example.com"
OTHER = "other.user@example.com"


async def login(client: httpx.AsyncClient, email: str = RAVI) -> str:
    """Signs in via the test-only endpoint and returns the user id."""
    r = await client.post("/api/v1/test/login", json={"email": email})
    assert r.status_code == 200, r.text
    me = await client.get("/api/v1/me")
    user_id: str = me.json()["id"]
    return user_id


@pytest.fixture
async def ravi(app_client: httpx.AsyncClient) -> str:
    return await login(app_client)


@pytest.fixture
async def other_client(app_client: httpx.AsyncClient) -> AsyncIterator[httpx.AsyncClient]:
    """A second signed-in user sharing the same app instance."""
    app = app_client.app  # type: ignore[attr-defined]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
        headers={"Origin": app.state.settings.app_base_url},
    ) as client:
        await login(client, OTHER)
        yield client
