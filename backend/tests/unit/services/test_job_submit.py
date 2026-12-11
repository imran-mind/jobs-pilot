from pathlib import Path

import pytest

from app.services.job_submit import SubmitJobIn, extract_posting, is_linkedin

PAGE = (Path(__file__).parents[2] / "fixtures" / "pages" / "job_posting.html").read_text()


def test_extracts_json_ld_job_posting() -> None:
    got = extract_posting(PAGE)
    assert got.title == "Staff Backend Engineer, Ledger"
    assert got.company == "Northwind Pay"
    assert got.location == "Bangalore, IN"
    assert got.posted_at is not None and got.posted_at.date().isoformat() == "2026-12-09"
    assert "• Kafka and event-driven design at scale" in got.description_text
    assert "Home Jobs About" not in got.description_text


def test_falls_back_to_main_content_and_meta() -> None:
    body = "Responsibilities: build the payouts platform. " * 10
    html = (
        "<html><head><title>Senior Engineer - Acme</title>"
        '<meta property="og:site_name" content="Acme"></head>'
        f"<body><nav>menu</nav><main><p>{body}</p></main><footer>legal</footer></body></html>"
    )
    got = extract_posting(html)
    assert got.title == "Senior Engineer - Acme" and got.company == "Acme"
    assert got.description_text.startswith("Responsibilities")
    assert "menu" not in got.description_text


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.linkedin.com/jobs/view/123", True),
        ("https://in.linkedin.com/jobs/view/123", True),
        ("https://lnkd.in/abc", True),
        ("https://boards.greenhouse.io/acme/jobs/1", False),
        ("https://notlinkedin.com/jobs/1", False),
    ],
)
def test_is_linkedin(url: str, expected: bool) -> None:
    assert is_linkedin(url) is expected


def test_needs_url_or_text() -> None:
    with pytest.raises(ValueError, match="Paste a job link"):
        SubmitJobIn(description_text="   ")
    assert SubmitJobIn(url="https://example.com/job/1").url is not None  # type: ignore[arg-type]
