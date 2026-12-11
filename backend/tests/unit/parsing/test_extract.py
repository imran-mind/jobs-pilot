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


def _zip(entries: dict[str, bytes]) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


async def test_docx_zip_bomb_is_refused_before_inflating() -> None:
    from app.parsing.errors import UnreadableDocument

    bomb = _zip({"word/document.xml": b"0" * 20_000_000})  # ~20 MB of zeros, tiny on disk
    assert len(bomb) < 100_000
    with pytest.raises(UnreadableDocument):
        await extract_text(bomb, DOCX_MIME)
    with pytest.raises(UnreadableDocument):  # total uncompressed size cap
        await extract_text(_zip({"a.xml": b"x" * 2000}), DOCX_MIME, max_uncompressed=1000)


async def test_pdf_page_cap() -> None:
    from app.parsing.errors import UnreadableDocument

    with pytest.raises(UnreadableDocument):
        await extract_text((DOCS / "ravi_resume.pdf").read_bytes(), PDF_MIME, max_pages=0)


async def test_slow_extraction_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    import app.parsing.pdf as pdf
    from app.parsing.errors import UnreadableDocument

    monkeypatch.setattr(pdf, "extract_pdf_text_sync", lambda data, pages: time.sleep(1) or "")
    with pytest.raises(UnreadableDocument):
        await extract_text(b"%PDF", PDF_MIME, time_limit=0.05)
