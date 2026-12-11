from app.cli.doctor import live_checks
from app.config import Settings
from app.db.client import Db
from app.db.indexes import JOBS_VECTOR_INDEX, apply_vector_indexes
from tests.integration.conftest import wait_for_search_index


async def test_live_checks_against_test_database(db: Db, test_settings: Settings) -> None:
    checks = {c.name: c for c in await live_checks(db, test_settings)}
    assert checks["database"].status == "ok"
    assert checks["vector index"].status == "fail" and "db-init" in checks["vector index"].fix

    await apply_vector_indexes(db, test_settings)
    await wait_for_search_index(db, "jobs", JOBS_VECTOR_INDEX)
    checks = {c.name: c for c in await live_checks(db, test_settings)}
    assert checks["vector index"].status == "ok"
    assert checks["boards"].status == "warn" and "boards import" in checks["boards"].fix


async def test_live_checks_report_unreachable_smtp(db: Db, test_settings: Settings) -> None:
    s = test_settings.model_copy(update={"email_provider": "mailpit", "smtp_port": 1})
    checks = {c.name: c for c in await live_checks(db, s)}
    assert checks["smtp"].status == "fail" and "make up" in checks["smtp"].fix
