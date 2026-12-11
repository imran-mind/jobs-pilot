import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from bson import ObjectId

from app.agents.deps import Deps
from app.config import Settings
from app.core.clock import FixedClock
from app.db.client import Db
from app.db.indexes import JOBS_VECTOR_INDEX, apply_vector_indexes
from app.db.repositories.jobs import JobRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.email.base import FakeEmailSender
from app.llm.fakes import FakeEmbeddings
from app.models.preferences import PreferencesContent
from app.services import profile_merge
from app.services.job_pipeline import run_ingest
from app.services.locations import normalize_location
from tests.conftest import FIXED_NOW
from tests.helpers import ravi_profile_content
from tests.integration.conftest import wait_for_search_index


@pytest.fixture
async def pool_deps(db: Db, test_settings: Settings) -> Deps:
    """Fixture job pool ingested (analysed + embedded) and the vector index queryable."""
    s = test_settings.model_copy(update={"job_sources": ["fixtures"]})
    deps = Deps(
        db=db,
        settings=s,
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
        embeddings=FakeEmbeddings(s.embedding_dimensions),
    )
    await apply_vector_indexes(db, s)
    run = await run_ingest(deps)
    assert run.status == "succeeded"
    await wait_for_search_index(db, "jobs", JOBS_VECTOR_INDEX)
    # Atlas Local indexes new vectors asynchronously; wait until all are searchable.
    jobs = JobRepository(db, deps.clock)
    probe = await deps.embeddings.aembed_query("engineer")
    for _ in range(60):
        if len(await jobs.vector_search(probe, limit=50)) >= 10:
            break
        await asyncio.sleep(1)
    return deps


RaviFactory = Callable[..., Any]


@pytest.fixture
def make_ravi(pool_deps: Deps) -> RaviFactory:
    async def make(**prefs: Any) -> ObjectId:
        deps = pool_deps
        uid = ObjectId()
        content = await ravi_profile_content()
        emb = await deps.embeddings.aembed_query(profile_merge.embedding_text(content))
        await ProfileRepository(deps.db, deps.clock).save_new_version(uid, content, "test", emb)
        defaults: dict[str, Any] = {
            "target_titles": ["Senior Backend Engineer"],
            "locations": [normalize_location("Bangalore"), normalize_location("Remote India")],
            "match_threshold": 60,
            "max_jobs_per_digest": 10,
        }
        defaults.update(prefs)
        await PreferencesRepository(deps.db, deps.clock).upsert(
            uid, PreferencesContent.model_validate(defaults)
        )
        return uid

    return make
