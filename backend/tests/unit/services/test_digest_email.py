from datetime import UTC, date, datetime

import pytest
from bson import ObjectId

from app.auth.signing import LinkSigner
from app.core.clock import FixedClock
from app.models.job import Job, JobLocation, Money
from app.models.match import Match, MatchBreakdown
from app.services import digest_email
from tests.conftest import make_settings

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 11, 2, 30, tzinfo=UTC)


def links() -> digest_email.LinkBuilder:
    signer = LinkSigner(make_settings(), FixedClock(NOW))
    return digest_email.LinkBuilder("https://app.example.com", signer, ObjectId())


def job(n: int) -> tuple[Match, Job]:
    j = Job.model_validate(
        {
            "_id": ObjectId(),
            "source": "fixtures",
            "source_job_id": str(n),
            "url": "u",
            "apply_url": "a",
            "title": f"Senior Backend Engineer {n}",
            "title_normalized": "",
            "company": "Northwind Pay",
            "company_normalized": "",
            "locations": [JobLocation(raw="Bangalore, IN")],
            "work_mode": "hybrid",
            "salary": Money(amount_min=4500000, amount_max=6000000, currency="INR"),
        }
    )
    m = Match(
        _id=ObjectId(),
        user_id=ObjectId(),
        job_id=j.oid,
        profile_version=1,
        score=95 - n,
        breakdown=MatchBreakdown(skills=1, seniority=1, domain=1, semantic=1),
        why_fits=["Kafka at Flipkart", "Payments at Razorpay", "Go APIs", "ignored 4th"],
        gaps=["No AWS", "second gap ignored"],
    )
    return m, j


def render(n: int, max_count: int, tailored: int = 0) -> digest_email.RenderedEmail:
    lb = links()
    jobs = [digest_email.digest_job(*job(i), i < tailored, lb) for i in range(n)]
    return digest_email.render_digest(
        first_name="Ravi",
        day=date(2026, 12, 11),
        jobs=jobs,
        jobs_checked=412,
        threshold=75,
        max_count=max_count,
        tailored_count=tailored,
        links=lb,
    )


def test_three_jobs_fewer_than_usual() -> None:
    e = render(3, 10, tailored=3)
    assert e.subject == "3 jobs worth your time · Fri, 11 Dec"
    assert "Morning, Ravi. We checked 412 new jobs. These 3 cleared your 75% bar." in e.text
    assert "Tailored resumes are ready for each." in e.text
    assert "Fewer than your usual 10, on purpose: we only send jobs that clear your bar." in e.text
    assert "Northwind Pay · Bangalore, IN · Hybrid · INR 45L–60L" in e.text
    assert "✓ Go APIs" in e.text and "ignored 4th" not in e.text
    assert "– No AWS" in e.text and "second gap" not in e.text
    assert e.text.count("Tailored resume: https://app.example.com/matches/") == 3


def test_max_count_has_no_fewer_note() -> None:
    e = render(5, 5)
    assert "Fewer than your usual" not in e.text and "Fewer than your usual" not in e.html
    assert "Tailored resume" not in e.text


def test_one_job_wording() -> None:
    e = render(1, 10, tailored=1)
    assert e.subject.startswith("1 job worth your time")
    assert "This one cleared your 75% bar. A tailored resume is ready for it." in e.text


def test_text_version_contains_every_html_link() -> None:
    e = render(3, 10, tailored=1)
    import re

    hrefs = {h.replace("&amp;", "&") for h in re.findall(r'href="([^"]+)"', e.html)}
    assert hrefs and all(h in e.text for h in hrefs)
    assert any("/api/v1/feedback/email?token=" in h for h in hrefs)
    assert any("/api/v1/email/unsubscribe?token=" in h for h in hrefs)
    assert e.headers["List-Unsubscribe"].startswith("<https://app.example.com/api/v1/email/")
    assert e.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"


def test_html_is_600px_tables_inline_css_no_images() -> None:
    e = render(3, 10)
    assert 'width="600"' in e.html and "max-width:600px" in e.html
    assert "<img" not in e.html and "<link" not in e.html and "<style" not in e.html
    assert 'name="color-scheme"' in e.html


def test_html_escapes_job_text() -> None:
    lb = links()
    m, j = job(0)
    j.title = "<script>alert(1)</script>"
    e = digest_email.render_digest(
        first_name=None,
        day=date(2026, 12, 11),
        jobs=[digest_email.digest_job(m, j, False, lb)],
        jobs_checked=1,
        threshold=75,
        max_count=10,
        tailored_count=0,
        links=lb,
    )
    assert "<script>" not in e.html and "&lt;script&gt;" in e.html
    assert "Morning. We checked 1 new job." in e.text


def test_nudge() -> None:
    e = digest_email.render_nudge(threshold=90, days=3, links=links())
    assert e.subject == "Nothing cleared your 90% bar for 3 days"
    assert "Lower the bar: https://app.example.com/settings#match-bar" in e.text


def test_skill_gap_section_only_when_given() -> None:
    plain = render(3, 10)
    assert "Skills worth a look" not in plain.html and "Skills worth a look" not in plain.text
    lb = links()
    line = "Cassandra appears in 67% of jobs you liked and isn't on your profile."
    email = digest_email.render_digest(
        first_name="Ravi",
        day=date(2026, 12, 14),
        jobs=[digest_email.digest_job(*job(0), False, lb)],
        jobs_checked=10,
        threshold=75,
        max_count=10,
        tailored_count=0,
        links=lb,
        skill_gaps=[line],
    )
    assert "Skills worth a look this week" in email.html
    assert "Cassandra appears in 67% of jobs you liked and isn&#39;t on your profile." in email.html
    assert f"- {line}" in email.text
