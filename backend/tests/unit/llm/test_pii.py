import pytest

from app.llm.pii import restore, scrub

pytestmark = pytest.mark.unit

SAMPLES = [
    ("Email ravi.menon@example.com today", "ravi.menon@example.com", "[EMAIL_1]"),
    ("Call +91 98450 12345", "+91 98450 12345", "[PHONE_1]"),
    ("Phone: (415) 555-0132", "(415) 555-0132", "[PHONE_1]"),
    ("Tel +49 30 12345678", "+49 30 12345678", "[PHONE_1]"),
    ("Mobile 9845012345", "9845012345", "[PHONE_1]"),
    ("See https://github.com/ravimenon/x.", "https://github.com/ravimenon/x", "[URL_1]"),
    ("linkedin.com/in/ravi-menon", "linkedin.com/in/ravi-menon", "[URL_1]"),
    ("12, 4th Cross Road, Indiranagar", "12, 4th Cross Road, Indiranagar", "[ADDRESS_1]"),
    ("221B Baker Street, London", "221B Baker Street, London", "[ADDRESS_1]"),
]


@pytest.mark.parametrize(("text", "pii", "placeholder"), SAMPLES)
def test_scrub_replaces_pii_and_restore_round_trips(text: str, pii: str, placeholder: str) -> None:
    scrubbed, mapping = scrub(text)
    assert pii not in scrubbed
    assert placeholder in scrubbed
    assert restore(scrubbed, mapping) == text


@pytest.mark.parametrize(
    "text",
    [
        "Built APIs in Node.js and Next.js",
        "Cut p99 latency to 80 ms at 12,000 rps",
        "Worked 2019 - 2023 on payments; reduced refunds by 38%",
        "Version 3.11.2 of Python, ISO 27001, AWS S3",
        "Managed a team of 8 across 3 time zones",
        "Salary ₹48,00,000 - ₹62,00,000",
    ],
)
def test_scrub_leaves_tech_terms_and_numbers_alone(text: str) -> None:
    scrubbed, mapping = scrub(text)
    assert scrubbed == text
    assert mapping == {}


def test_same_value_reuses_placeholder() -> None:
    scrubbed, mapping = scrub("a@b.co and again a@b.co")
    assert scrubbed == "[EMAIL_1] and again [EMAIL_1]"
    assert len(mapping) == 1
