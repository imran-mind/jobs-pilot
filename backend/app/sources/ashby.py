"""Ashby public Job Posting API: `GET api.ashbyhq.com/posting-api/job-board/{name}`
(`includeCompensation=true`). No key needed. Checked 11 Dec 2026 against
https://developers.ashbyhq.com/docs/public-job-posting-api."""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any

from app.models.job import CompanyBoard, JobLocation, NormalizedJob, WorkModeOrUnknown
from app.sources.base import RawJob, SourceHttp
from app.sources.normalize import finalize, parse_datetime, parse_location, parse_salary

BASE_URL = "https://api.ashbyhq.com/posting-api/job-board"
_WORKPLACE: dict[str, WorkModeOrUnknown] = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
}


def _location(name: str, address: dict[str, Any] | None) -> JobLocation:
    postal = (address or {}).get("postalAddress") or address or {}
    parts = [
        postal.get("addressLocality"),
        postal.get("addressRegion"),
        postal.get("addressCountry"),
    ]
    detailed = ", ".join(p for p in parts if p)
    loc = parse_location(detailed or name)
    loc.raw = name or detailed
    return loc


class AshbySource:
    name = "ashby"

    def __init__(self, http: SourceHttp, board: CompanyBoard) -> None:
        self.http = http
        self.board = board

    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]:
        data = await self.http.get_json(
            f"{BASE_URL}/{self.board.board_token}", {"includeCompensation": "true"}
        )
        for item in data.get("jobs") or []:
            if item.get("isListed") is False:
                continue
            yield RawJob(self.name, item, {"company": self.board.company})

    def normalize(self, raw: RawJob) -> NormalizedJob:
        p = raw.payload
        locs = [_location(p.get("location") or "", p.get("address"))]
        for sec in p.get("secondaryLocations") or []:
            locs.append(_location(sec.get("location") or "", sec.get("address")))
        comp = p.get("compensation") or {}
        salary_text = comp.get("scrapeableCompensationSalarySummary") or comp.get(
            "compensationTierSummary"
        )
        mode = _WORKPLACE.get((p.get("workplaceType") or "").lower(), "unknown")
        if mode == "unknown" and p.get("isRemote"):
            mode = "remote"
        job_id = p.get("id") or (p.get("jobUrl") or "").rstrip("/").rsplit("/", 1)[-1]
        job = NormalizedJob(
            source="ashby",
            source_job_id=f"{self.board.board_token}:{job_id}",
            url=p.get("jobUrl") or "",
            apply_url=p.get("applyUrl") or p.get("jobUrl") or "",
            title=p.get("title") or "",
            title_normalized="",
            company=raw.context.get("company") or self.board.company,
            company_normalized="",
            locations=locs,
            work_mode=mode,
            salary=parse_salary(salary_text),
            description_html=p.get("descriptionHtml") or "",
            description_text=p.get("descriptionPlain") or "",
            posted_at=parse_datetime(p.get("publishedAt")),
        )
        return finalize(job)
