"""Lever public Postings API: `GET api.lever.co/v0/postings/{company}?mode=json`. No key needed."""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from app.models.job import CompanyBoard, NormalizedJob, SalaryPeriod, WorkModeOrUnknown
from app.sources.base import RawJob, SourceHttp
from app.sources.normalize import finalize, parse_datetime, parse_location, salary_from_range

BASE_URL = "https://api.lever.co/v0/postings"
_INTERVALS: dict[str, SalaryPeriod] = {
    "per-year-salary": "year",
    "per-month-salary": "month",
    "per-hour-wage": "hour",
    "per-day-wage": "day",
}
_WORKPLACE: dict[str, WorkModeOrUnknown] = {
    "remote": "remote",
    "hybrid": "hybrid",
    "on-site": "onsite",
    "onsite": "onsite",
}


def _lists_html(lists: list[dict[str, Any]]) -> str:
    return "".join(f"<h3>{x.get('text', '')}</h3><ul>{x.get('content', '')}</ul>" for x in lists)


class LeverSource:
    name = "lever"

    def __init__(self, http: SourceHttp, board: CompanyBoard) -> None:
        self.http = http
        self.board = board

    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]:
        data = await self.http.get_json(f"{BASE_URL}/{self.board.board_token}", {"mode": "json"})
        for item in data or []:
            yield RawJob(self.name, item, {"company": self.board.company})

    def normalize(self, raw: RawJob) -> NormalizedJob:
        p = raw.payload
        cats = p.get("categories") or {}
        locs = cats.get("allLocations") or ([cats["location"]] if cats.get("location") else [])
        sr = p.get("salaryRange") or {}
        html = (
            (p.get("description") or "")
            + _lists_html(p.get("lists") or [])
            + (p.get("additional") or "")
        )
        job = NormalizedJob(
            source="lever",
            source_job_id=f"{self.board.board_token}:{p.get('id')}",
            url=p.get("hostedUrl") or "",
            apply_url=p.get("applyUrl") or p.get("hostedUrl") or "",
            title=p.get("text") or "",
            title_normalized="",
            company=raw.context.get("company") or self.board.company,
            company_normalized="",
            locations=[parse_location(x) for x in locs],
            work_mode=_WORKPLACE.get((p.get("workplaceType") or "").lower(), "unknown"),
            salary=salary_from_range(
                sr.get("min"),
                sr.get("max"),
                sr.get("currency"),
                _INTERVALS.get(sr.get("interval") or "", "year"),
            ),
            description_html=html,
            posted_at=parse_datetime(p.get("createdAt")),
        )
        return finalize(job)
