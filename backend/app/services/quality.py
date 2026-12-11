"""Job quality flags: stale, ghost and scam heuristics (vision §5.3). Pure functions."""

import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

from app.models.job import Job, Quality

STALE_AFTER_DAYS = 30
STALE_REPOSTS = 3
SIGNALS_PATH = Path(__file__).resolve().parent.parent / "data" / "scam_signals.yaml"


@lru_cache(maxsize=1)
def scam_signals() -> dict[str, list[str]]:
    data = yaml.safe_load(SIGNALS_PATH.read_text())
    return {k: [str(x).lower() for x in v] for k, v in data.items()}


def stale_reasons(job: Job, now: datetime, stale_after_days: int = STALE_AFTER_DAYS) -> list[str]:
    reasons = []
    if job.posted_at and now - job.posted_at > timedelta(days=stale_after_days):
        reasons.append(f"posted more than {stale_after_days} days ago")
    if job.repost_count >= STALE_REPOSTS:
        reasons.append(f"reposted {job.repost_count} times")
    return reasons


def scam_reasons(job: Job) -> list[str]:
    reasons = []
    text = f"{job.title}\n{job.description_text}".lower()
    if not job.company.strip():
        reasons.append("no company named")
    signals = scam_signals()
    if any(s in text for s in signals["payment_requests"]):
        reasons.append("asks for a payment")
    if any(s in text for s in signals["too_good"]) or re.search(
        r"earn\s+[₹$€£]?\s?[\d,]+\s*(?:per|a|/)\s*(?:week|day)", text
    ):
        reasons.append("unrealistic pay claims")
    personal = [s for s in signals["personal_contact"] if s in text]
    has_ats_link = job.source in {"greenhouse", "lever", "ashby"}
    if personal and not has_ats_link:
        reasons.append("contact only via personal channels (" + ", ".join(personal) + ")")
    return reasons


def assess(job: Job, now: datetime, stale_after_days: int = STALE_AFTER_DAYS) -> Quality:
    stale = stale_reasons(job, now, stale_after_days)
    scam = scam_reasons(job)
    # One weak signal (e.g. a gmail address) is not enough to drop a job.
    is_scam = len(scam) >= 2 or "asks for a payment" in scam
    return Quality(is_stale=bool(stale), is_suspected_scam=is_scam, reasons=stale + scam)


def should_close(last_seen_at: datetime | None, now: datetime, close_after_days: int = 7) -> bool:
    return last_seen_at is not None and now - last_seen_at > timedelta(days=close_after_days)
