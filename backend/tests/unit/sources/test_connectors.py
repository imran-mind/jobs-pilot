import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.models.job import CompanyBoard
from app.sources.adzuna import AdzunaQuery, AdzunaSource, build_queries
from app.sources.ashby import AshbySource
from app.sources.base import SourceError, SourceHttp
from app.sources.greenhouse import GreenhouseSource
from app.sources.lever import LeverSource

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "sources"


def load(name: str) -> Any:
    return json.loads((FIX / name).read_text())


def http(client: httpx.AsyncClient) -> SourceHttp:
    return SourceHttp(client, per_second=0, backoff_base=0.001)


async def collect(src: Any) -> list[Any]:
    return [src.normalize(r) async for r in src.fetch(None)]


ADZ = "https://api.adzuna.com/v1/api/jobs"


def test_build_queries_unions_titles_and_countries() -> None:
    qs = build_queries(
        ["Senior Backend Engineer", "senior backend  engineer", "Staff Engineer"],
        [
            {"kind": "city", "country_code": "IN"},
            {"kind": "remote_region", "region": "EU", "country_code": None},
            {"kind": "city", "country_code": "JP"},  # not configured
        ],
        ["in", "us", "de", "nl"],
    )
    assert {(q.country, q.what, q.remote) for q in qs} == {
        ("in", "senior backend engineer", False),
        ("in", "staff engineer", False),
        ("de", "senior backend engineer", True),
        ("de", "staff engineer", True),
        ("nl", "senior backend engineer", True),
        ("nl", "staff engineer", True),
    }
    remote = build_queries(["X"], [{"kind": "remote_global"}], ["in", "us"])
    assert {(q.country, q.remote) for q in remote} == {("in", True), ("us", True)}


@respx.mock
async def test_adzuna_paginates_normalizes_and_retries_429() -> None:
    in1 = respx.get(f"{ADZ}/in/search/1").mock(
        side_effect=[httpx.Response(429), httpx.Response(200, json=load("adzuna/in_page1.json"))]
    )
    in2 = respx.get(f"{ADZ}/in/search/2").mock(
        return_value=httpx.Response(200, json=load("adzuna/in_page2.json"))
    )
    us1 = respx.get(f"{ADZ}/us/search/1").mock(
        return_value=httpx.Response(200, json=load("adzuna/us_page1.json"))
    )
    async with httpx.AsyncClient() as client:
        src = AdzunaSource(
            http(client),
            "id",
            "key",
            [AdzunaQuery("in", "backend engineer"), AdzunaQuery("us", "backend engineer")],
            per_page=3,
        )
        jobs = await collect(src)
    assert in1.call_count == 2 and in2.call_count == 1 and us1.call_count == 1
    assert in1.calls.last.request.url.params["what"] == "backend engineer"
    assert len(jobs) == 4
    first = jobs[0]
    assert (first.source, first.source_job_id) == ("adzuna", "4001")
    assert first.title == "Senior Backend Engineer"
    assert first.company_normalized == "northwind pay"
    assert (first.locations[0].city, first.locations[0].country_code) == ("Bangalore", "IN")
    assert first.salary is not None
    assert (first.salary.amount_min, first.salary.currency) == (2500000, "INR")
    assert first.apply_url == "https://www.adzuna.example/land/ad/4001"
    # Predicted salaries are not real offers: dropped.
    assert jobs[1].salary is None and jobs[1].title == "Senior Java Developer"
    assert jobs[2].work_mode == "remote" and jobs[2].locations[0].country_code == "IN"
    assert jobs[3].salary is not None and jobs[3].salary.currency == "USD"
    assert jobs[3].locations[0].country_code == "US"


@respx.mock
async def test_adzuna_budget_is_enforced() -> None:
    route = respx.get(url__regex=rf"{ADZ}/.*").mock(
        return_value=httpx.Response(200, json=load("adzuna/in_page1.json"))
    )
    async with httpx.AsyncClient() as client:
        src = AdzunaSource(
            http(client),
            "id",
            "key",
            [AdzunaQuery("in", "a"), AdzunaQuery("in", "b")],
            per_page=3,
            daily_budget=2,
        )
        await collect(src)
    assert route.call_count == 2
    assert src.budget_exhausted


@respx.mock
async def test_http_gives_up_after_retries() -> None:
    respx.get("https://api.example/x").mock(return_value=httpx.Response(503))
    async with httpx.AsyncClient() as client:
        h = SourceHttp(client, per_second=0, max_retries=2, backoff_base=0.001)
        with pytest.raises(SourceError, match="HTTP 503"):
            await h.get_json("https://api.example/x")
        assert h.calls == 3


def board(provider: str, token: str, company: str) -> CompanyBoard:
    return CompanyBoard(provider=provider, board_token=token, company=company)  # type: ignore[arg-type]


@respx.mock
async def test_greenhouse_normalization() -> None:
    respx.get("https://boards-api.greenhouse.io/v1/boards/northwindpay/jobs").mock(
        return_value=httpx.Response(200, json=load("greenhouse/northwindpay.json"))
    )
    async with httpx.AsyncClient() as client:
        jobs = await collect(
            GreenhouseSource(http(client), board("greenhouse", "northwindpay", "Northwind Pay"))
        )
    a, b = jobs
    assert a.source_job_id == "northwindpay:7001"
    assert a.description_text == "Build the ledger.\n\n• Java\n• Kafka"
    assert a.posted_at is not None and a.posted_at.isoformat() == "2026-12-09T09:00:00-05:00"
    assert a.company_info.industry == "Engineering"
    assert [loc.city for loc in b.locations] == [None, "Bangalore"]
    assert b.locations[0].country_code == "IN"
    assert b.title == "Platform Engineer" and b.work_mode == "hybrid"


@respx.mock
async def test_lever_normalization() -> None:
    respx.get("https://api.lever.co/v0/postings/orbit").mock(
        return_value=httpx.Response(200, json=load("lever/orbit.json"))
    )
    async with httpx.AsyncClient() as client:
        (job,) = await collect(
            LeverSource(http(client), board("lever", "orbit", "Orbit Logistics"))
        )
    assert job.source_job_id == "orbit:a1b2c3"
    assert job.apply_url.endswith("/apply")
    assert job.title == "Senior Software Engineer - Backend"
    assert job.work_mode == "hybrid"
    assert [loc.city for loc in job.locations] == ["Bangalore", "Hyderabad"]
    assert job.salary is not None
    assert (job.salary.amount_min, job.salary.amount_max, job.salary.currency) == (
        3000000,
        4500000,
        "INR",
    )
    assert "Requirements" in job.description_text and "• Java" in job.description_text


@respx.mock
async def test_ashby_normalization_skips_unlisted() -> None:
    respx.get("https://api.ashbyhq.com/posting-api/job-board/kestrel").mock(
        return_value=httpx.Response(200, json=load("ashby/kestrel.json"))
    )
    async with httpx.AsyncClient() as client:
        jobs = await collect(AshbySource(http(client), board("ashby", "kestrel", "Kestrel Cloud")))
    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_job_id == "kestrel:9f8e7d"
    assert job.work_mode == "remote"
    assert job.locations[0].region == "EU" or job.locations[0].country_code == "DE"
    assert job.locations[1].city == "Berlin"
    assert job.salary is not None
    assert (job.salary.amount_min, job.salary.amount_max, job.salary.currency) == (
        80000,
        95000,
        "EUR",
    )
    assert job.description_text == "Ship features end to end."


@respx.mock
async def test_broken_board_raises_source_error() -> None:
    respx.get("https://api.lever.co/v0/postings/gone").mock(return_value=httpx.Response(404))
    async with httpx.AsyncClient() as client:
        with pytest.raises(SourceError, match="404"):
            await collect(LeverSource(http(client), board("lever", "gone", "Gone")))
