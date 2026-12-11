from datetime import timedelta
from typing import Any

import pytest
from bson import ObjectId

from app.models.job import Job, JobLocation
from app.services.dedupe import (
    choose_canonical,
    description_similarity,
    is_duplicate,
)
from app.services.quality import assess, scam_reasons, should_close, stale_reasons
from app.sources.normalize import finalize
from tests.conftest import FIXED_NOW

pytestmark = pytest.mark.unit

DESC = (
    "We move money for 20 million merchants. You will design and run the payment ledger "
    "services in Java and Kafka on Kubernetes. Six years of backend experience."
)


def job(**kw: Any) -> Job:
    base: dict[str, Any] = {
        "_id": ObjectId(),
        "source": "greenhouse",
        "source_job_id": str(ObjectId()),
        "url": "https://x",
        "apply_url": "https://x",
        "title": "Senior Backend Engineer, Payments",
        "title_normalized": "",
        "company": "Northwind Pay",
        "company_normalized": "",
        "locations": [JobLocation(raw="Bangalore", city="Bangalore", country_code="IN")],
        "description_text": DESC,
        "posted_at": FIXED_NOW - timedelta(days=1),
        "first_seen_at": FIXED_NOW,
    }
    base.update(kw)
    j = Job.model_validate(base)
    finalize(j)
    return j


def test_same_fingerprint_is_duplicate() -> None:
    a = job()
    b = job(source="adzuna", title="Sr. Backend Engineer, Payments", company="Northwind Pay Ltd")
    assert a.fingerprint == b.fingerprint
    assert is_duplicate(a, b)


def test_fuzzy_title_and_description_is_duplicate() -> None:
    a = job()
    c = job(
        source="adzuna",
        title="Senior Backend Engineers, Payments",
        description_text=DESC + " Apply now.",
    )
    assert description_similarity(a.description_text, c.description_text) >= 0.85
    assert c.fingerprint != a.fingerprint
    assert is_duplicate(a, c)


@pytest.mark.parametrize(
    "other",
    [
        {"locations": [JobLocation(raw="Dublin", city="Dublin", country_code="IE")]},
        {"title": "Backend Engineer, Payments"},  # different seniority
        {"title": "Staff Backend Engineer, Payments"},
        {"company": "Southwind Pay"},
        {
            # near-identical title (different fingerprint) but a different description
            "title": "Senior Backend Engineers, Payments",
            "description_text": "Totally different role about mobile apps in Swift.",
        },
    ],
)
def test_not_duplicates(other: dict[str, Any]) -> None:
    assert not is_duplicate(job(), job(source="adzuna", **other))


def test_canonical_prefers_ats_then_first_seen() -> None:
    ats = job(source="lever", first_seen_at=FIXED_NOW)
    agg = job(source="adzuna", first_seen_at=FIXED_NOW - timedelta(days=3))
    assert choose_canonical(agg, ats) == (ats, agg)
    old = job(first_seen_at=FIXED_NOW - timedelta(days=2))
    new = job(first_seen_at=FIXED_NOW)
    assert choose_canonical(new, old) == (old, new)


@pytest.mark.parametrize(
    ("kw", "expected"),
    [
        ({"posted_at": FIXED_NOW - timedelta(days=31)}, ["posted more than 30 days ago"]),
        ({"posted_at": FIXED_NOW - timedelta(days=29)}, []),
        ({"repost_count": 3}, ["reposted 3 times"]),
        ({"repost_count": 2}, []),
    ],
)
def test_stale(kw: dict[str, Any], expected: list[str]) -> None:
    assert stale_reasons(job(**kw), FIXED_NOW) == expected


@pytest.mark.parametrize(
    ("kw", "reason", "scam"),
    [
        ({"company": ""}, "no company named", False),
        (
            {"description_text": "Pay a small registration fee to start."},
            "asks for a payment",
            True,
        ),
        (
            {"description_text": "Earn ₹50,000 per week from home."},
            "unrealistic pay claims",
            False,
        ),
        (
            {"source": "adzuna", "description_text": "Send your CV on WhatsApp only."},
            "contact only via personal channels (whatsapp)",
            False,
        ),
        (
            {"source": "adzuna", "company": "", "description_text": "Telegram us to apply."},
            "no company named",
            True,
        ),
    ],
)
def test_scam_signals(kw: dict[str, Any], reason: str, scam: bool) -> None:
    j = job(**kw)
    assert reason in scam_reasons(j)
    assert assess(j, FIXED_NOW).is_suspected_scam is scam


def test_clean_job_has_no_flags() -> None:
    q = assess(job(), FIXED_NOW)
    assert q.model_dump() == {"is_stale": False, "is_suspected_scam": False, "reasons": []}


def test_ats_gmail_contact_is_not_flagged() -> None:
    assert scam_reasons(job(description_text="Questions? recruiter@gmail.com")) == []


@pytest.mark.parametrize(("days", "closed"), [(8, True), (7, False), (1, False)])
def test_should_close(days: int, closed: bool) -> None:
    assert should_close(FIXED_NOW - timedelta(days=days), FIXED_NOW) is closed
