import pytest

from app.config import Settings
from app.db.client import Db
from app.db.indexes import JOBS_VECTOR_INDEX, apply_vector_indexes
from tests.integration.conftest import wait_for_search_index

pytestmark = pytest.mark.integration


async def test_db_init_creates_queryable_vector_index_idempotently(
    db: Db, test_settings: Settings
) -> None:
    await apply_vector_indexes(db, test_settings)
    await apply_vector_indexes(db, test_settings)
    await wait_for_search_index(db, "jobs", JOBS_VECTOR_INDEX)
