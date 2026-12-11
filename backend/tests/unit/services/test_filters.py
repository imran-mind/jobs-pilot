from typing import Any

import pytest

from app.models.job import JDAnalysis, Job, Money, Quality
from app.models.preferences import PreferencesContent
from app.services.filters import apply_all
from app.services.locations import normalize_location
from app.sources.normalize import parse_location

pytestmark = pytest.mark.unit


def job(
    loc: str | list[str] = "Bangalore",
    mode: str = "hybrid",
    salary: Money | None = None,
    visa: bool | None = None,
    **kw: Any,
) -> Job:
    locs = [loc] if isinstance(loc, str) else loc
    return Job.model_validate(
        {
            "source": "fixtures",
            "source_job_id": "1",
            "url": "u",
            "apply_url": "u",
            "title": "Senior Backend Engineer",
            "title_normalized": "senior backend engineer",
            "company": kw.pop("company", "Northwind Pay"),
            "company_normalized": kw.pop("company_normalized", "northwind pay"),
            "locations": [parse_location(x) for x in locs],
            "work_mode": mode,
            "salary": salary,
            "analysis": JDAnalysis(visa_sponsorship=visa, domain=kw.pop("domain", [])),
            **kw,
        }
    )


def prefs(locs: list[str] | None = None, **kw: Any) -> PreferencesContent:
    return PreferencesContent(
        locations=[normalize_location(x) for x in (locs if locs is not None else ["Bangalore"])],
        **kw,
    )


INR = "INR"


@pytest.mark.parametrize(
    ("j", "p", "check", "outcome"),
    [
        # --- location / work mode, India
        (job("Bengaluru, Karnataka, India", "hybrid"), prefs(), "location", "pass"),
        (job("Bangalore", "onsite"), prefs(), "location", "pass"),
        (job("Pune, Maharashtra, India", "onsite"), prefs(), "location", "fail"),
        (job("Hyderabad (Hybrid)", "hybrid"), prefs(), "location", "fail"),  # hybrid = on-site
        (job("Remote - India", "remote"), prefs(), "location", "pass"),  # remote in my country
        (job("Remote - US", "remote"), prefs(), "location", "fail"),
        (job("Remote", "remote"), prefs(), "location", "unknown"),
        (job("Pune", "onsite"), prefs(["Bangalore", "Pune"]), "location", "pass"),
        (job("Pune", "onsite"), prefs(["India"]), "location", "pass"),
        (job("Pune", "onsite"), prefs([]), "location", "pass"),
        # --- remote-global and remote regions
        (job("Remote", "remote"), prefs(["Remote"]), "location", "pass"),
        (job("Remote - US", "remote"), prefs(["Remote · global"]), "location", "pass"),
        (job("Remote (Europe)", "remote"), prefs(["Remote Europe"]), "location", "pass"),
        (job("Berlin, Germany", "remote"), prefs(["Remote Europe"]), "location", "pass"),
        (job("Remote - India", "remote"), prefs(["Remote Europe"]), "location", "fail"),
        (job("Remote", "remote"), prefs(["Remote Europe"]), "location", "unknown"),
        (job("Berlin, Germany", "onsite"), prefs(["Remote · global"]), "location", "fail"),
        # --- US / EU cities
        (job("San Francisco, CA", "onsite"), prefs(["San Francisco"]), "location", "pass"),
        (job("New York, NY", "hybrid"), prefs(["San Francisco"]), "location", "fail"),
        (job("London, England, United Kingdom", "hybrid"), prefs(["London"]), "location", "pass"),
        (job(["Dublin", "Berlin, Germany"], "onsite"), prefs(["Berlin"]), "location", "pass"),
        (job("", "onsite"), prefs(), "location", "unknown"),
        # --- work mode
        (job(mode="onsite"), prefs(work_modes=["remote", "hybrid"]), "work_mode", "fail"),
        (job(mode="remote"), prefs(work_modes=["remote"]), "work_mode", "pass"),
        (job(mode="unknown"), prefs(work_modes=["remote"]), "work_mode", "unknown"),
        # --- salary
        (
            job(salary=Money(amount_min=4_000_000, amount_max=5_500_000, currency=INR)),
            prefs(salary_floor={"amount": 4_500_000, "currency": INR}),
            "salary",
            "pass",
        ),
        (
            job(salary=Money(amount_min=2_000_000, amount_max=3_000_000, currency=INR)),
            prefs(salary_floor={"amount": 4_500_000, "currency": INR}),
            "salary",
            "fail",
        ),
        (
            job(salary=Money(amount_min=150_000, amount_max=180_000, currency="USD")),
            prefs(salary_floor={"amount": 4_500_000, "currency": INR}),
            "salary",
            "unknown",
        ),
        (job(), prefs(salary_floor={"amount": 4_500_000, "currency": INR}), "salary", "unknown"),
        (
            job(salary=Money(amount_min=80, currency="USD", period="hour")),
            prefs(salary_floor={"amount": 150_000, "currency": "USD"}),
            "salary",
            "pass",  # 80/h ≈ 166k/yr
        ),
        (
            job(salary=Money(amount_min=60, currency="USD", period="hour")),
            prefs(salary_floor={"amount": 150_000, "currency": "USD"}),
            "salary",
            "fail",
        ),
        (job(), prefs(), "salary", "pass"),
        # --- work authorization
        (
            job("Berlin, Germany", visa=False),
            prefs(work_authorization=[{"country_code": "DE", "status": "needs_sponsorship"}]),
            "work_auth",
            "fail",
        ),
        (
            job("Berlin, Germany", visa=True),
            prefs(work_authorization=[{"country_code": "DE", "status": "needs_sponsorship"}]),
            "work_auth",
            "pass",
        ),
        (
            job("Berlin, Germany", visa=None),
            prefs(work_authorization=[{"country_code": "DE", "status": "needs_sponsorship"}]),
            "work_auth",
            "unknown",
        ),
        (
            job("Bangalore", visa=False),
            prefs(work_authorization=[{"country_code": "IN", "status": "citizen"}]),
            "work_auth",
            "pass",
        ),
        (
            job("Seattle, WA", visa=None),
            prefs(work_authorization=[{"country_code": "IN", "status": "citizen"}]),
            "work_auth",
            "unknown",
        ),
        # --- exclusions
        (
            job(company_info={"industry": "Gambling"}),
            prefs(excluded_industries=["gambling"]),
            "industry",
            "fail",
        ),
        (job(domain=["payments"]), prefs(excluded_industries=["Payments"]), "industry", "fail"),
        (job(domain=["payments"]), prefs(excluded_industries=["crypto"]), "industry", "pass"),
        (
            job(company="Northwind Pay Pvt. Ltd."),
            prefs(excluded_companies=["Northwind Pay"]),
            "company",
            "fail",
        ),
        (job(), prefs(excluded_companies=["Southwind"]), "company", "pass"),
        # --- quality
        (
            job(quality=Quality(is_suspected_scam=True, reasons=["asks for a payment"])),
            prefs(),
            "quality",
            "fail",
        ),
        (job(quality=Quality(is_stale=True)), prefs(), "quality", "pass"),  # down-rank only
    ],
)
def test_checks(j: Job, p: PreferencesContent, check: str, outcome: str) -> None:
    result = apply_all(j, p)
    assert result.checks[check].outcome == outcome, result.checks[check]
    assert result.passed is all(c.outcome != "fail" for c in result.checks.values())


def test_overall_pass_allows_unknowns_and_reports_them() -> None:
    r = apply_all(
        job("Remote", "remote"), prefs(salary_floor={"amount": 4_500_000, "currency": INR})
    )
    assert r.passed
    assert r.summary()["location"] == "unknown" and r.summary()["salary"] == "unknown"


def test_any_fail_fails_overall_with_reasons() -> None:
    r = apply_all(job("Pune", "onsite"), prefs())
    assert not r.passed
    assert r.failed_reasons == ["location: Based in Pune, not in your locations"]
