from pathlib import Path

import pytest

from app.parsing import DOCX_MIME, PDF_MIME, extract_text
from app.parsing.errors import NoExtractableText
from app.parsing.linkedin import looks_like_linkedin_export, split_sections

pytestmark = pytest.mark.unit
DOCS = Path(__file__).parents[2] / "fixtures" / "documents"


async def test_resume_pdf_extracts_key_lines() -> None:
    text = await extract_text((DOCS / "ravi_resume.pdf").read_bytes(), PDF_MIME)
    assert "Ravi Menon" in text
    assert "SDE III — Flipkart, Bangalore" in text
    assert (
        "• Built idempotent payment-status consumers on Kafka, cutting duplicate refunds by" in text
    )
    assert "\n" in text


async def test_resume_docx_extracts_bullets_and_tables() -> None:
    text = await extract_text((DOCS / "ravi_resume.docx").read_bytes(), DOCX_MIME)
    assert "• Built REST and gRPC APIs in Go for merchant payouts" in text
    assert (
        "B.Tech, Computer Science | National Institute of Technology Calicut | 2013 – 2017" in text
    )


async def test_linkedin_sections_detected() -> None:
    text = await extract_text((DOCS / "ravi_linkedin.pdf").read_bytes(), PDF_MIME)
    sections = split_sections(text)
    assert {"Contact", "Top Skills", "Certifications", "Summary", "Experience", "Education"} <= set(
        sections
    )
    assert "Senior Software Engineer" in sections["Experience"]
    assert "Kafka" in sections["Top Skills"]
    assert looks_like_linkedin_export(text)


async def test_resume_is_not_a_linkedin_export() -> None:
    text = await extract_text((DOCS / "ravi_resume.pdf").read_bytes(), PDF_MIME)
    assert not looks_like_linkedin_export(text)


async def test_image_only_pdf_raises_user_facing_error() -> None:
    with pytest.raises(NoExtractableText) as exc:
        await extract_text((DOCS / "scanned.pdf").read_bytes(), PDF_MIME)
    assert exc.value.message == "This PDF looks like an image. Please upload a text PDF or DOCX."
