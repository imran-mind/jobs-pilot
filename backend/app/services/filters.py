"""Hard filters from preferences (product rule 4). Pure functions.

Each check returns pass | fail | unknown with a reason. A job with any `fail` is never sent;
`unknown` is let through and stored on the match for transparency.
"""

from typing import Literal

from pydantic import BaseModel

from app.models.job import Job, JobLocation, Money
from app.models.preferences import Location, PreferencesContent
from app.services.locations import country_in_region
from app.sources.normalize import normalize_company

Outcome = Literal["pass", "fail", "unknown"]
CHECKS = ("work_mode", "location", "salary", "work_auth", "industry", "company", "quality")

# Rough working time per year, to compare hourly/daily/monthly pay with a yearly floor.
PER_YEAR = {"year": 1, "month": 12, "day": 260, "hour": 2080}


class Check(BaseModel):
    outcome: Outcome
    reason: str | None = None


class FilterResult(BaseModel):
    passed: bool
    checks: dict[str, Check]

    @property
    def failed_reasons(self) -> list[str]:
        return [f"{k}: {c.reason}" for k, c in self.checks.items() if c.outcome == "fail"]

    def summary(self) -> dict[str, Outcome]:
        return {k: c.outcome for k, c in self.checks.items()}


def ok(reason: str | None = None) -> Check:
    return Check(outcome="pass", reason=reason)


def fail(reason: str) -> Check:
    return Check(outcome="fail", reason=reason)


def unknown(reason: str) -> Check:
    return Check(outcome="unknown", reason=reason)


def _job_mode(job: Job) -> str:
    if job.work_mode != "unknown":
        return job.work_mode
    if job.analysis and job.analysis.work_mode != "unknown":
        return job.analysis.work_mode
    return "unknown"


def check_work_mode(job: Job, prefs: PreferencesContent) -> Check:
    mode = _job_mode(job)
    if mode == "unknown":
        return unknown("The posting doesn't say if it's remote, hybrid or on-site")
    if mode not in prefs.work_modes:
        return fail(f"{mode} work isn't in your preferences")
    return ok()


def _place_matches(loc: JobLocation, pref: Location) -> bool:
    if pref.kind == "city":
        if pref.city and loc.city:
            return pref.city.lower() == loc.city.lower()
        return False
    if pref.kind == "country":
        return bool(pref.country_code and loc.country_code == pref.country_code)
    return False


def _remote_matches(loc: JobLocation, pref: Location) -> bool | None:
    """True/False, or None when the remote job doesn't say where it hires."""
    if pref.kind == "remote_global":
        return True
    if pref.kind == "remote_region":
        if not loc.country_code and not loc.region:
            return None
        region = pref.region or pref.country_code
        if loc.country_code and (
            loc.country_code == pref.country_code or country_in_region(loc.country_code, region)
        ):
            return True
        return bool(loc.region and region and loc.region == region)
    # A city or country preference also accepts remote work within that country.
    if pref.country_code and loc.country_code:
        return loc.country_code == pref.country_code
    if pref.kind == "city" and not loc.country_code and not loc.region:
        return None
    return False


def check_location(job: Job, prefs: PreferencesContent) -> Check:
    if not prefs.locations:
        return ok("No location preference")
    mode = _job_mode(job)
    locs = job.locations or [JobLocation(raw="")]
    if mode == "remote":
        results = [_remote_matches(loc, p) for loc in locs for p in prefs.locations]
        if any(r is True for r in results):
            return ok()
        if any(r is None for r in results):
            return unknown("Remote, but the posting doesn't say where it hires")
        return fail("Remote role outside your regions")
    # On-site and hybrid (and unknown mode) need the place itself to match.
    if not any(loc.city or loc.country_code for loc in locs):
        return unknown("The posting doesn't give a location")
    if any(_place_matches(loc, p) for loc in locs for p in prefs.locations):
        return ok()
    where = ", ".join(
        loc.city or loc.country_code or loc.raw for loc in locs if loc.raw or loc.city
    )
    return fail(f"Based in {where}, not in your locations")


def _annual(money: Money) -> tuple[float | None, float | None]:
    factor = PER_YEAR.get(money.period, 1)
    lo = money.amount_min * factor if money.amount_min else None
    hi = money.amount_max * factor if money.amount_max else None
    return lo, hi


def check_salary(job: Job, prefs: PreferencesContent) -> Check:
    floor = prefs.salary_floor
    if floor is None or floor.amount <= 0:
        return ok("No salary floor")
    money = job.salary or (job.analysis.salary if job.analysis else None)
    if money is None:
        return unknown("No salary listed")
    if money.currency.upper() != floor.currency.upper():
        return unknown(f"Salary is in {money.currency}, your floor is in {floor.currency}")
    lo, hi = _annual(money)
    top = hi or lo
    if top is None:
        return unknown("No salary listed")
    if top < floor.amount:
        return fail(f"Pays up to {money.currency} {int(top):,}, below your floor")
    return ok()


def _job_countries(job: Job) -> set[str]:
    return {loc.country_code for loc in job.locations if loc.country_code}


def check_work_auth(job: Job, prefs: PreferencesContent) -> Check:
    if not prefs.work_authorization:
        return ok("No work authorization set")
    countries = _job_countries(job)
    if not countries:
        if _job_mode(job) == "remote":
            return ok()
        return unknown("The posting doesn't say which country")
    status = {a.country_code: a.status for a in prefs.work_authorization}
    sponsorship = job.analysis.visa_sponsorship if job.analysis else None
    outcomes: list[Check] = []
    for c in countries:
        s = status.get(c)
        if s in {"citizen", "permit"}:
            outcomes.append(ok())
        elif s == "needs_sponsorship":
            if sponsorship is True:
                outcomes.append(ok("Sponsors visas"))
            elif sponsorship is False:
                outcomes.append(fail(f"Needs sponsorship in {c} and the job doesn't sponsor"))
            else:
                outcomes.append(unknown(f"Needs sponsorship in {c}; the posting doesn't say"))
        else:
            outcomes.append(unknown(f"No work authorization set for {c}"))
    if any(o.outcome == "pass" for o in outcomes):
        return ok()
    if any(o.outcome == "unknown" for o in outcomes):
        return next(o for o in outcomes if o.outcome == "unknown")
    return outcomes[0]


def check_industry(job: Job, prefs: PreferencesContent) -> Check:
    if not prefs.excluded_industries:
        return ok()
    excluded = {x.strip().lower() for x in prefs.excluded_industries if x.strip()}
    labels = [job.company_info.industry or ""]
    if job.analysis:
        labels += job.analysis.domain
    for label in labels:
        low = label.strip().lower()
        if low and any(x == low or x in low.split() or low in x for x in excluded):
            return fail(f"{label} is in your industries to avoid")
    return ok()


def check_company(job: Job, prefs: PreferencesContent) -> Check:
    if not prefs.excluded_companies:
        return ok()
    excluded = {normalize_company(c) for c in prefs.excluded_companies}
    key = job.company_normalized or normalize_company(job.company)
    if key in excluded:
        return fail(f"You excluded {job.company}")
    return ok()


def check_quality(job: Job) -> Check:
    if job.quality.is_suspected_scam:
        return fail("Looks like a scam: " + "; ".join(job.quality.reasons))
    return ok()


def apply_all(job: Job, prefs: PreferencesContent) -> FilterResult:
    checks = {
        "work_mode": check_work_mode(job, prefs),
        "location": check_location(job, prefs),
        "salary": check_salary(job, prefs),
        "work_auth": check_work_auth(job, prefs),
        "industry": check_industry(job, prefs),
        "company": check_company(job, prefs),
        "quality": check_quality(job),
    }
    return FilterResult(
        passed=all(c.outcome != "fail" for c in checks.values()),
        checks=checks,
    )
