"""`email-preview digest --fixture ravi`: render the digest with fictional data to a file."""

from datetime import date
from pathlib import Path

import typer
from bson import ObjectId

from app.auth.signing import LinkSigner
from app.config import get_settings
from app.core.clock import SystemClock
from app.models.job import Job, JobLocation, Money
from app.models.match import Match, MatchBreakdown
from app.services import digest_email

email_preview_cli = typer.Typer(no_args_is_help=True, help="Render emails to files")

# Fictional persona and companies only (CLAUDE.md: no real personal data).
RAVI_JOBS = [
    (
        "Senior Backend Engineer, Payments",
        "Northwind Pay",
        "Bangalore, IN",
        "hybrid",
        Money(amount_min=4500000, amount_max=6000000, currency="INR"),
        95,
        [
            "Years of Java, Spring Boot and Kafka at Flipkart, the core of this role",
            "Payments experience at Razorpay matches their ledger work",
        ],
        "No AWS on your profile; it's a nice-to-have here",
    ),
    (
        "Senior Software Engineer, Checkout",
        "Lumen Retail",
        "Remote, India",
        "remote",
        None,
        80,
        ["Cut checkout p99 latency at Flipkart with Redis caching"],
        None,
    ),
    (
        "Backend Engineer III (Go)",
        "Quill Lending",
        "Bangalore, IN",
        "onsite",
        Money(amount_min=3800000, amount_max=None, currency="INR"),
        77,
        ["Built Go payout APIs at Razorpay"],
        "Lending domain is new for you",
    ),
]


def fixture_jobs(links: digest_email.LinkBuilder, tailored: int) -> list[digest_email.DigestJob]:
    out = []
    for n, (title, company, loc, mode, salary, score, why, gap) in enumerate(RAVI_JOBS):
        job = Job.model_validate(
            {
                "_id": ObjectId(),
                "source": "fixtures",
                "source_job_id": f"preview-{n}",
                "url": "https://jobs.example.com",
                "apply_url": "https://jobs.example.com/apply",
                "title": title,
                "title_normalized": title.lower(),
                "company": company,
                "company_normalized": company.lower(),
                "locations": [JobLocation(raw=loc)],
                "work_mode": mode,
                "salary": salary,
            }
        )
        match = Match(
            _id=ObjectId(),
            user_id=links.user_id,
            job_id=job.oid,
            profile_version=1,
            score=score,
            breakdown=MatchBreakdown(skills=90, seniority=100, domain=80, semantic=70),
            why_fits=why,
            gaps=[gap] if gap else [],
        )
        out.append(digest_email.digest_job(match, job, n < tailored, links))
    return out


@email_preview_cli.command("digest")
def digest(
    fixture: str = typer.Option("ravi", "--fixture", help="Fixture persona (ravi)"),
    out: Path = typer.Option(Path("digest-preview.html"), "--out", help="HTML file to write"),
    text: bool = typer.Option(False, "--text", help="Also write the plain-text version"),
) -> None:
    """Render the digest email for a fixture persona."""
    if fixture != "ravi":
        raise typer.BadParameter("only the 'ravi' fixture exists")
    settings = get_settings()
    links = digest_email.LinkBuilder(
        settings.app_base_url, LinkSigner(settings, SystemClock()), ObjectId()
    )
    email = digest_email.render_digest(
        first_name="Ravi",
        day=date(2026, 12, 11),
        jobs=fixture_jobs(links, tailored=3),
        jobs_checked=412,
        threshold=75,
        max_count=10,
        tailored_count=3,
        links=links,
    )
    out.write_text(email.html)
    if text:
        out.with_suffix(".txt").write_text(email.text)
    typer.echo(f"{email.subject}\nwrote {out}")
