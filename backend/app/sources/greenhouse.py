"""Greenhouse public Job Board API:
`GET boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`.
No key needed. `content` is entity-escaped HTML."""

from collections.abc import AsyncIterator
from datetime import datetime

from app.models.job import CompanyBoard, CompanyInfo, NormalizedJob
from app.sources.base import RawJob, SourceHttp
from app.sources.normalize import finalize, parse_datetime, parse_location

BASE_URL = "https://boards-api.greenhouse.io/v1/boards"


class GreenhouseSource:
    name = "greenhouse"

    def __init__(self, http: SourceHttp, board: CompanyBoard) -> None:
        self.http = http
        self.board = board

    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]:
        data = await self.http.get_json(
            f"{BASE_URL}/{self.board.board_token}/jobs", {"content": "true"}
        )
        for item in data.get("jobs") or []:
            yield RawJob(self.name, item, {"company": self.board.company})

    def normalize(self, raw: RawJob) -> NormalizedJob:
        p = raw.payload
        loc_name = (p.get("location") or {}).get("name") or ""
        parts = [x.strip() for x in loc_name.split(";") if x.strip()] or [loc_name]
        url = p.get("absolute_url") or ""
        departments = [d.get("name") for d in p.get("departments") or [] if d.get("name")]
        job = NormalizedJob(
            source="greenhouse",
            source_job_id=f"{self.board.board_token}:{p.get('id')}",
            url=url,
            apply_url=url,
            title=p.get("title") or "",
            title_normalized="",
            company=p.get("company_name") or raw.context.get("company") or "",
            company_normalized="",
            company_info=CompanyInfo(industry=departments[0] if departments else None),
            locations=[parse_location(x) for x in parts],
            description_html=p.get("content") or "",
            posted_at=parse_datetime(p.get("first_published") or p.get("updated_at")),
        )
        return finalize(job)
