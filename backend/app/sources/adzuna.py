"""Adzuna aggregator connector (India, US, UK and EU countries).

API checked 11 Dec 2026 against https://developer.adzuna.com/docs/search:
`GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` with `app_id`, `app_key`,
`what`, `where`, `results_per_page`, `content-type=application/json`. Results carry `id`,
`title`, `description` (a snippet only), `redirect_url`, `created`, `company.display_name`,
`location.display_name/area`, `salary_min/max`, `salary_is_predicted`, `category.label`.
Terms: free developer access needs an app id + key, results must link back via
`redirect_url`, and calls are rate limited, so we keep a daily call budget.
"""

from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog

from app.models.job import CompanyInfo, NormalizedJob
from app.sources.base import RawJob, SourceHttp
from app.sources.normalize import finalize, parse_datetime, parse_location, salary_from_range

log = structlog.get_logger(__name__)

BASE_URL = "https://api.adzuna.com/v1/api/jobs"
COUNTRY_CURRENCY = {
    "in": "INR",
    "us": "USD",
    "gb": "GBP",
    "de": "EUR",
    "nl": "EUR",
    "fr": "EUR",
    "es": "EUR",
    "it": "EUR",
    "at": "EUR",
    "be": "EUR",
    "pl": "PLN",
    "ca": "CAD",
    "au": "AUD",
    "sg": "SGD",
}
REGION_COUNTRIES = {"EU": ["de", "nl", "fr", "es", "it"], "EMEA": ["gb", "de", "nl", "fr"]}


@dataclass(frozen=True)
class AdzunaQuery:
    country: str
    what: str
    remote: bool = False


def build_queries(
    titles: Iterable[str],
    locations: Iterable[dict[str, Any]],
    configured: list[str],
) -> list[AdzunaQuery]:
    """Union of active users' target titles × countries from their locations.

    Remote-global (or a remote region) searches every configured country (or the region's
    countries) with a 'remote' keyword. Deduplicated across users.
    """
    configured_set = [c.lower() for c in configured]
    countries: set[tuple[str, bool]] = set()
    for loc in locations:
        kind = loc.get("kind")
        code = (loc.get("country_code") or "").lower()
        if kind == "remote_global":
            countries.update((c, True) for c in configured_set)
        elif kind == "remote_region":
            region = loc.get("region") or ""
            targets = [code] if code else REGION_COUNTRIES.get(region, [])
            countries.update((c, True) for c in targets if c in configured_set)
        elif code and code in configured_set:
            countries.add((code, False))
    uniq_titles = sorted({" ".join(t.lower().split()) for t in titles if t.strip()})
    return [
        AdzunaQuery(country=c, what=t, remote=remote)
        for c, remote in sorted(countries)
        for t in uniq_titles
    ]


class AdzunaSource:
    name = "adzuna"

    def __init__(
        self,
        http: SourceHttp,
        app_id: str,
        app_key: str,
        queries: list[AdzunaQuery],
        *,
        daily_budget: int = 200,
        max_pages: int = 3,
        per_page: int = 50,
        max_days_old: int = 3,
    ) -> None:
        self.http = http
        self.app_id = app_id
        self.app_key = app_key
        self.queries = queries
        self.daily_budget = daily_budget
        self.max_pages = max_pages
        self.per_page = per_page
        self.max_days_old = max_days_old
        self.calls = 0
        self.budget_exhausted = False

    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]:
        for q in self.queries:
            for page in range(1, self.max_pages + 1):
                if self.calls >= self.daily_budget:
                    self.budget_exhausted = True
                    log.warning("adzuna.budget_exhausted", calls=self.calls)
                    return
                self.calls += 1
                params = {
                    "app_id": self.app_id,
                    "app_key": self.app_key,
                    "what": f"{q.what} remote" if q.remote else q.what,
                    "results_per_page": self.per_page,
                    "max_days_old": self.max_days_old,
                    "sort_by": "date",
                    "content-type": "application/json",
                }
                data = await self.http.get_json(f"{BASE_URL}/{q.country}/search/{page}", params)
                results = data.get("results") or []
                for item in results:
                    yield RawJob(self.name, item, {"country": q.country})
                if len(results) < self.per_page:
                    break

    def normalize(self, raw: RawJob) -> NormalizedJob:
        p = raw.payload
        country = raw.context.get("country", "")
        loc_name = (p.get("location") or {}).get("display_name") or ""
        area = (p.get("location") or {}).get("area") or []
        location = parse_location(loc_name or ", ".join(reversed(area)))
        if not location.country_code and country:
            location.country_code = country.upper()
            location.region = location.region or country.upper()
        salary = None
        if not p.get("salary_is_predicted") or str(p.get("salary_is_predicted")) == "0":
            salary = salary_from_range(
                p.get("salary_min"), p.get("salary_max"), COUNTRY_CURRENCY.get(country)
            )
        url = p.get("redirect_url") or ""
        job = NormalizedJob(
            source="adzuna",
            source_job_id=str(p.get("id")),
            url=url,
            apply_url=url,
            title=p.get("title") or "",
            title_normalized="",
            company=(p.get("company") or {}).get("display_name") or "",
            company_normalized="",
            company_info=CompanyInfo(industry=(p.get("category") or {}).get("label")),
            locations=[location],
            salary=salary,
            description_html="",
            description_text=(p.get("description") or "").strip(),
            posted_at=parse_datetime(p.get("created")),
        )
        return finalize(job)
