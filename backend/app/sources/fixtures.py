"""`JOB_SOURCES=fixtures`: a deterministic source for e2e and local demos.

Reads `tests/fixtures/sources/fixture_jobs.json` (fictional companies). `posted_days_ago` is
relative to the injected clock so fixtures never go stale.
"""

import json
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from pathlib import Path

from app.core.clock import Clock
from app.models.job import CompanyInfo, NormalizedJob
from app.sources.base import RawJob
from app.sources.normalize import finalize, parse_location, parse_salary

DEFAULT_PATH = Path("tests/fixtures/sources/fixture_jobs.json")


class FixtureSource:
    name = "fixtures"

    def __init__(self, clock: Clock, path: Path = DEFAULT_PATH) -> None:
        self.clock = clock
        self.path = path

    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]:
        for item in json.loads(self.path.read_text()):
            yield RawJob(self.name, item)

    def normalize(self, raw: RawJob) -> NormalizedJob:
        p = raw.payload
        posted = self.clock.now() - timedelta(days=float(p.get("posted_days_ago", 0)))
        job = NormalizedJob(
            # A fixture may pose as an aggregator copy to exercise cross-source dedupe.
            source=p.get("source", "fixtures"),
            source_job_id=p["id"],
            url=p["url"],
            apply_url=p["url"],
            title=p["title"],
            title_normalized="",
            company=p.get("company") or "",
            company_normalized="",
            company_info=CompanyInfo(**(p.get("company_info") or {})),
            locations=[parse_location(p["location"])],
            salary=parse_salary(p.get("salary")),
            description_html=p.get("description_html") or "",
            posted_at=posted,
        )
        return finalize(job)
