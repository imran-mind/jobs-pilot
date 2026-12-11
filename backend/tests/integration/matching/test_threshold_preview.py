import httpx
import pytest

from app.agents.deps import Deps
from app.db.repositories.jobs import JobRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.services import threshold_preview
from tests.integration.matching.conftest import RaviFactory

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _fresh_cache() -> None:
    threshold_preview.clear_cache()


async def test_estimate_counts_only_filtered_jobs_and_is_cached(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    deps = pool_deps
    uid = await make_ravi()
    profile = await ProfileRepository(deps.db, deps.clock).get_current(uid)
    prefs = await PreferencesRepository(deps.db, deps.clock).get(uid)
    assert profile is not None and prefs is not None
    jobs = JobRepository(deps.db, deps.clock)

    scores, hit = await threshold_preview.cached_scores(
        jobs, uid, profile, prefs, deps.settings, deps.clock
    )
    assert not hit
    # Same three jobs the matching graph keeps at threshold 60 (Northwind, Lumen, Quill),
    # plus the ones below the bar; the three location-filtered jobs never count.
    assert sum(1 for s in scores if s >= 60) == 3
    assert threshold_preview.per_day(scores, 60) == round(3 / 7, 1)
    assert threshold_preview.per_day(scores, 50) >= threshold_preview.per_day(scores, 90)

    again, hit = await threshold_preview.cached_scores(
        jobs, uid, profile, prefs, deps.settings, deps.clock
    )
    assert hit and again == scores

    # Changing preferences changes the cache key.
    narrower = prefs.model_copy(update={"work_modes": ["onsite"]})
    _, hit = await threshold_preview.cached_scores(
        jobs, uid, profile, narrower, deps.settings, deps.clock
    )
    assert not hit


async def test_preview_requires_profile(app_client: httpx.AsyncClient, ravi: str) -> None:
    r = await app_client.get("/api/v1/preferences/threshold-preview")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "profile_required"
