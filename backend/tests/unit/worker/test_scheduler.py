from app.worker.main import build_scheduler
from tests.conftest import make_settings


def test_scheduler_runs_ingest_digests_and_weekly_insights() -> None:
    scheduler = build_scheduler(make_settings(), None)
    jobs = {j.id: j for j in scheduler.get_jobs()}
    assert set(jobs) == {"ingest", "digest_tick", "insights_tick"}
    assert jobs["insights_tick"].func_ref == "app.worker.main:scheduled_insights"
