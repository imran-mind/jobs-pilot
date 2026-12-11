import pytest

from app.models.job import JobLocation, NormalizedJob
from app.sources.normalize import (
    clean_title,
    content_hash,
    detect_work_mode,
    finalize,
    fingerprint,
    html_to_text,
    normalize_company,
    normalize_title,
    parse_datetime,
    parse_location,
    parse_salary,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sr. Backend Engineer", "Senior Backend Engineer"),
        ("Jr Developer", "Junior Developer"),
        ("Senior Software Engineer (m/f/d)", "Senior Software Engineer"),
        ("Backend Engineer - Remote", "Backend Engineer"),
        ("Data Engineer | Bangalore", "Data Engineer"),
        ("Urgent Hiring Senior Java Developer", "Senior Java Developer"),
        ("SDE III", "SDE III"),
        ("Staff Engineer, Payments", "Staff Engineer, Payments"),
    ],
)
def test_clean_title(raw: str, expected: str) -> None:
    assert clean_title(raw) == expected


def test_normalize_title_key() -> None:
    assert normalize_title("Sr. Backend Engineer (m/f/d)") == "senior backend engineer"
    assert normalize_title("C++ Developer") == "c++ developer"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Flipkart Internet Pvt. Ltd.", "flipkart internet"),
        ("Stripe, Inc.", "stripe"),
        ("Zalando SE", "zalando se"),
        ("Booking.com B.V.", "booking com"),
        ("Procter & Gamble", "procter and gamble"),
        ("Razorpay Software Private Limited", "razorpay"),
        ("Group", "group"),
    ],
)
def test_normalize_company(raw: str, expected: str) -> None:
    assert normalize_company(raw) == expected


@pytest.mark.parametrize(
    ("raw", "city", "country", "region"),
    [
        ("Bengaluru, Karnataka, India", "Bangalore", "IN", "IN"),
        ("Bangalore", "Bangalore", "IN", "IN"),
        ("Gurgaon, Haryana", "Gurugram", "IN", "IN"),
        ("San Francisco, CA", "San Francisco", "US", "US"),
        ("Austin, TX, United States", "Austin", "US", "US"),
        ("Portland, OR", "Portland", "US", "US"),
        ("London, England, United Kingdom", "London", "GB", "GB"),
        ("Berlin, Germany", "Berlin", "DE", "DE"),
        ("Remote - Europe", None, None, "EU"),
        ("Remote", None, None, None),
        ("India", None, "IN", "IN"),
    ],
)
def test_parse_location(
    raw: str, city: str | None, country: str | None, region: str | None
) -> None:
    loc = parse_location(raw)
    assert (loc.city, loc.country_code, loc.region) == (city, country, region)
    assert loc.raw == raw


@pytest.mark.parametrize(
    ("texts", "mode"),
    [
        (("Remote - US",), "remote"),
        (("Bangalore (Hybrid)",), "hybrid"),
        (("Berlin", "This is an on-site role"), "onsite"),
        (("Pune",), "unknown"),
        (("Work from home",), "remote"),
    ],
)
def test_detect_work_mode(texts: tuple[str, ...], mode: str) -> None:
    assert detect_work_mode(*texts) == mode


@pytest.mark.parametrize(
    ("text", "lo", "hi", "currency", "period"),
    [
        ("₹25–35 LPA", 2_500_000, 3_500_000, "INR", "year"),
        ("INR 18,00,000 - 24,00,000 per annum", 1_800_000, 2_400_000, "INR", "year"),
        ("12 Lakhs", 1_200_000, None, "INR", "year"),
        ("$150,000 - $180,000 a year", 150_000, 180_000, "USD", "year"),
        ("$150k–$180k", 150_000, 180_000, "USD", "year"),
        ("$60/hr", 60, None, "USD", "hour"),
        ("$8,000 per month", 8_000, None, "USD", "month"),
        ("€55k - €70k", 55_000, 70_000, "EUR", "year"),
        ("€45.000 – €60.000", 45_000, 60_000, "EUR", "year"),
        ("£70,000", 70_000, None, "GBP", "year"),
    ],
)
def test_parse_salary(text: str, lo: float, hi: float | None, currency: str, period: str) -> None:
    m = parse_salary(text)
    assert m is not None
    assert (m.amount_min, m.amount_max, m.currency, m.period) == (lo, hi, currency, period)


@pytest.mark.parametrize("text", ["", None, "Competitive", "DOE"])
def test_parse_salary_none(text: str | None) -> None:
    assert parse_salary(text) is None


def test_html_to_text_keeps_lists_and_unescapes() -> None:
    html = (
        "&lt;p&gt;About us&lt;/p&gt;&lt;ul&gt;"
        "&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;Kafka&lt;/li&gt;&lt;/ul&gt;"
    )
    assert html_to_text(html) == "About us\n\n• Python\n• Kafka"
    assert html_to_text("<script>x</script><p>Hi&nbsp;there</p>") == "Hi there"


def test_hashes_are_stable_and_change_with_content() -> None:
    a = content_hash("Sr. Backend Engineer", "Stripe, Inc.", "Build  APIs")
    b = content_hash("Senior Backend Engineer", "Stripe", "build apis")
    assert a == b
    assert a != content_hash("Senior Backend Engineer", "Stripe", "Build payments")
    loc = [JobLocation(raw="Bengaluru", city="Bangalore", country_code="IN")]
    assert fingerprint("Stripe", "Backend Engineer", loc) != fingerprint(
        "Stripe", "Backend Engineer", [JobLocation(raw="Dublin", city="Dublin")]
    )


def test_parse_datetime() -> None:
    assert parse_datetime("2026-12-10T08:00:00Z").isoformat() == "2026-12-10T08:00:00+00:00"  # type: ignore[union-attr]
    assert parse_datetime(1_765_353_600_000) == parse_datetime(1_765_353_600)
    assert parse_datetime("nope") is None


def test_finalize_fills_derived_fields() -> None:
    job = finalize(
        NormalizedJob(
            source="greenhouse",
            source_job_id="1",
            url="https://x",
            apply_url="https://x",
            title="Sr. Backend Engineer - Remote",
            title_normalized="",
            company="Acme Inc.",
            company_normalized="",
            locations=[parse_location("Remote - India")],
            description_html="<p>Build things</p>",
        )
    )
    assert job.title == "Senior Backend Engineer"
    assert job.title_normalized == "senior backend engineer"
    assert job.company_normalized == "acme"
    assert job.work_mode == "remote"
    assert job.description_text == "Build things"
    assert len(job.content_hash) == 64 and job.fingerprint
