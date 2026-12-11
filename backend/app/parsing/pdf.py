"""PDF text extraction: pdfplumber first, pypdf as a fallback."""

import asyncio
import io

import pdfplumber
import structlog
from pypdf import PdfReader

from app.parsing.errors import NoExtractableText, UnreadableDocument
from app.parsing.text import normalize_text

log = structlog.get_logger(__name__)
MIN_CHARS = 40


def _pdfplumber(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join(page.extract_text(x_tolerance=1.5) or "" for page in pdf.pages)


def _pypdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def extract_pdf_text_sync(data: bytes) -> str:
    text = ""
    try:
        text = _pdfplumber(data)
    except Exception as exc:
        log.warning("parsing.pdfplumber_failed", error=str(exc)[:200])
    if len(text.strip()) < MIN_CHARS:
        try:
            text = _pypdf(data) or text
        except Exception as exc:
            log.warning("parsing.pypdf_failed", error=str(exc)[:200])
            if not text.strip():
                raise UnreadableDocument() from exc
    normalized = normalize_text(text)
    if len(normalized) < MIN_CHARS:
        raise NoExtractableText()
    return normalized


async def extract_pdf_text(data: bytes) -> str:
    return await asyncio.to_thread(extract_pdf_text_sync, data)
