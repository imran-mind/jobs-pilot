"""Compose the digest and nudge emails (docs/ui-guidelines.md, screen 7).

Plain data in, (subject, html, text, headers) out. 600 px table layout with inline CSS so it
survives Gmail and Outlook; no images; every link also appears in the text version.
"""

from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

from bson import ObjectId
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.auth.signing import LinkSigner
from app.models.job import Job
from app.models.match import Match

TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "email"


@dataclass
class DigestJob:
    score: int
    title: str
    meta: str
    why_fits: list[str]
    gap: str | None
    view_url: str
    tailored_url: str | None
    feedback: dict[str, str]


@dataclass
class RenderedEmail:
    subject: str
    html: str
    text: str
    headers: dict[str, str] = field(default_factory=dict)


@lru_cache(maxsize=1)
def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=select_autoescape(["html.j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def nice_date(day: date) -> str:
    return f"{day:%a}, {day.day} {day:%b}"


def subject_for(count: int, day: date) -> str:
    noun = "job" if count == 1 else "jobs"
    return f"{count} {noun} worth your time · {nice_date(day)}"


def fewer_note(count: int, max_count: int) -> str | None:
    """Never pad: say so when fewer than the usual number went out."""
    if count >= max_count:
        return None
    return f"Fewer than your usual {max_count}, on purpose: we only send jobs that clear your bar."


def salary_text(job: Job) -> str | None:
    s = job.salary
    if s is None or (s.amount_min is None and s.amount_max is None):
        return None

    def fmt(v: float) -> str:
        if s.currency == "INR" and v >= 100000:
            return f"{v / 100000:g}L"
        if v >= 1000:
            return f"{v / 1000:g}k"
        return f"{v:g}"

    lo, hi = s.amount_min, s.amount_max
    amount = f"{fmt(lo)}–{fmt(hi)}" if lo and hi and lo != hi else fmt(lo or hi or 0)
    return f"{s.currency} {amount}"


def meta_line(job: Job) -> str:
    parts = [job.company]
    if job.locations:
        parts.append(job.locations[0].raw)
    if job.work_mode != "unknown" and job.work_mode not in parts[-1].lower():
        parts.append(job.work_mode.capitalize())
    salary = salary_text(job)
    if salary:
        parts.append(salary)
    return " · ".join(parts)


class LinkBuilder:
    def __init__(self, base_url: str, signer: LinkSigner, user_id: ObjectId) -> None:
        self.base = base_url.rstrip("/")
        self.signer = signer
        self.user_id = user_id

    def app(self, path: str) -> str:
        return f"{self.base}{path}"

    def feedback(self, match_id: ObjectId) -> dict[str, str]:
        return {
            kind: f"{self.base}/api/v1/feedback/email?token="
            + self.signer.sign(self.user_id, kind, match_id)
            for kind in ("good_fit", "not_for_me", "applied")
        }

    def unsubscribe(self) -> str:
        token = self.signer.sign(self.user_id, "unsubscribe")
        return f"{self.base}/api/v1/email/unsubscribe?token={token}"

    def pause_week(self) -> str:
        token = self.signer.sign(self.user_id, "pause_week")
        return f"{self.base}/api/v1/email/unsubscribe?token={token}"

    def footer(self) -> dict[str, str]:
        return {
            "change_bar": self.app("/settings#match-bar"),
            "change_filters": self.app("/settings"),
            "pause_week": self.pause_week(),
            "unsubscribe": self.unsubscribe(),
        }

    def list_unsubscribe_headers(self) -> dict[str, str]:
        return {
            "List-Unsubscribe": f"<{self.unsubscribe()}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }


def digest_job(match: Match, job: Job, has_tailored: bool, links: LinkBuilder) -> DigestJob:
    view = links.app(f"/matches/{match.id_str}")
    return DigestJob(
        score=match.score,
        title=job.title,
        meta=meta_line(job),
        why_fits=match.why_fits[:3],
        gap=match.gaps[0] if match.gaps else None,
        view_url=view,
        tailored_url=f"{view}#tailored-resume" if has_tailored else None,
        feedback=links.feedback(match.oid),
    )


def render_digest(
    *,
    first_name: str | None,
    day: date,
    jobs: list[DigestJob],
    jobs_checked: int,
    threshold: int,
    max_count: int,
    tailored_count: int,
    links: LinkBuilder,
    skill_gaps: list[str] | None = None,
) -> RenderedEmail:
    count = len(jobs)
    subject = subject_for(count, day)
    hello = f"Morning, {first_name}." if first_name else "Morning."
    cleared = (
        f"This one cleared your {threshold}% bar."
        if count == 1
        else f"These {count} cleared your {threshold}% bar."
    )
    checked = f"{jobs_checked:,} new job" + ("" if jobs_checked == 1 else "s")
    greeting = f"{hello} We checked {checked}. {cleared}"
    if tailored_count:
        greeting += (
            " A tailored resume is ready for it."
            if count == 1
            else " Tailored resumes are ready for each."
            if tailored_count == count
            else f" Tailored resumes are ready for the top {tailored_count}."
        )
    ctx = {
        "subject": subject,
        "heading": subject.split(" · ")[0].capitalize(),
        "preheader": jobs[0].title + " and more" if count > 1 else (jobs[0].title if jobs else ""),
        "greeting": greeting,
        "jobs": jobs,
        "fewer_note": fewer_note(count, max_count),
        "skill_gaps": skill_gaps or [],
        "links": links.footer(),
    }
    env = _env()
    return RenderedEmail(
        subject=subject,
        html=env.get_template("digest.html.j2").render(**ctx),
        text=env.get_template("digest.txt.j2").render(**ctx),
        headers=links.list_unsubscribe_headers(),
    )


def render_nudge(*, threshold: int, days: int, links: LinkBuilder) -> RenderedEmail:
    subject = f"Nothing cleared your {threshold}% bar for {days} days"
    ctx = {
        "subject": subject,
        "heading": subject,
        "body": (
            "We're still checking new jobs every day, but none have cleared your bar. "
            "We never pad the digest, so you're hearing from us only this once. "
            "A slightly lower bar or wider filters would bring in more."
        ),
        "links": links.footer(),
    }
    env = _env()
    return RenderedEmail(
        subject=subject,
        html=env.get_template("nudge.html.j2").render(**ctx),
        text=env.get_template("nudge.txt.j2").render(**ctx),
        headers=links.list_unsubscribe_headers(),
    )


def alert_subject(job: DigestJob) -> str:
    return f"{job.score}% match, just posted: {job.title}"


def render_alert(*, job: DigestJob, alert_threshold: int, links: LinkBuilder) -> RenderedEmail:
    """A single very-high match, sent right after ingestion (S70). Same layout as the digest."""
    subject = alert_subject(job)
    ctx = {
        "subject": subject,
        "heading": "A top match, just posted",
        "preheader": job.title,
        "greeting": (
            f"This one scored {job.score}%, above your {alert_threshold}% alert bar. "
            "Early applicants hear back more often, so we didn't wait for your digest. "
            "It won't be in the digest again."
        ),
        "jobs": [job],
        "fewer_note": None,
        "skill_gaps": [],
        "links": links.footer(),
    }
    env = _env()
    return RenderedEmail(
        subject=subject,
        html=env.get_template("digest.html.j2").render(**ctx),
        text=env.get_template("digest.txt.j2").render(**ctx),
        headers=links.list_unsubscribe_headers(),
    )
