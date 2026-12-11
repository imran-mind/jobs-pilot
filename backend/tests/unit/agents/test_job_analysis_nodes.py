from typing import Any

import pytest

from app.agents.deps import Deps
from app.agents.job_analysis import nodes
from app.core.clock import FixedClock
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures, register_fixture
from app.models.job import ANALYSIS_SCHEMA_VERSION, JDAnalysis, Job
from tests.conftest import FIXED_NOW, make_settings

pytestmark = pytest.mark.unit
CONFIG: Any = {"metadata": {"graph": "job_analysis"}}


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


def deps() -> Deps:
    return Deps(
        db=None, settings=make_settings(), clock=FixedClock(FIXED_NOW), email=FakeEmailSender()
    )  # type: ignore[arg-type]


def test_clean_description_scrubs_contacts_and_truncates() -> None:
    out = nodes.clean_description(
        {"description": "Mail jobs@northwind.example or call +91 98450 12345. " + "x " * 9000}
    )
    assert "jobs@northwind.example" not in out["text"]
    assert "98450" not in out["text"]
    assert len(out["text"]) <= nodes.MAX_CHARS + 2


async def test_analyze_and_normalize_skills() -> None:
    register_fixture(
        "job_analysis.analyze",
        {
            "seniority": "senior",
            "min_years": 6,
            "must_have_skills": ["Java", "k8s", "Kafka", "java"],
            "nice_to_have_skills": ["Golang", "Kubernetes"],
            "domain": ["Payments "],
            "responsibilities": ["Run the ledger", " "],
            "work_mode": "hybrid",
            "visa_sponsorship": None,
            "salary": {"amount_min": 4000000, "amount_max": 5500000, "currency": "INR"},
        },
    )
    d = deps()
    state = {"title": "Senior Backend Engineer", "company": "Northwind Pay", "text": "..."}
    state |= await nodes.analyze_jd(state, CONFIG, d)  # type: ignore[arg-type]
    state |= {"content_hash": "abc"}
    out = nodes.normalize_skills(state, d)  # type: ignore[arg-type]
    a = JDAnalysis.model_validate(out["analysis"])
    assert [s.canonical for s in a.must_have_skills] == ["java", "kubernetes", "kafka"]
    # nice-to-haves never repeat a must-have
    assert [s.canonical for s in a.nice_to_have_skills] == ["go"]
    assert a.domain == ["payments"] and a.responsibilities == ["Run the ledger"]
    assert a.salary is not None and a.salary.period == "year"
    assert a.content_hash == "abc" and a.schema_version == ANALYSIS_SCHEMA_VERSION
    assert a.analyzed_at == FIXED_NOW


def _job(**kw: Any) -> Job:
    return Job.model_validate(
        {
            "source": "fixtures",
            "source_job_id": "1",
            "url": "u",
            "apply_url": "u",
            "title": "t",
            "title_normalized": "t",
            "company": "c",
            "company_normalized": "c",
            "content_hash": "h1",
            **kw,
        }
    )


@pytest.mark.parametrize(
    ("analysis", "current"),
    [
        (None, False),
        ({"content_hash": "h1"}, True),
        ({"content_hash": "h0"}, False),
        ({"content_hash": "h1", "schema_version": 0}, False),
    ],
)
def test_skip_logic(analysis: dict[str, Any] | None, current: bool) -> None:
    assert nodes.is_current(_job(analysis=analysis)) is current
