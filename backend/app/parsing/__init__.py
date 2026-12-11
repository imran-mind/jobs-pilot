"""Document text extraction (no LLM)."""

import asyncio

from app.parsing.docx import extract_docx_text
from app.parsing.errors import UnreadableDocument
from app.parsing.pdf import extract_pdf_text

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MIME = "application/pdf"


async def extract_text(
    data: bytes,
    mime_type: str,
    *,
    time_limit: float = 30,
    max_pages: int = 30,
    max_uncompressed: int = 50 * 1024 * 1024,
) -> str:
    """Bounded: a document that takes longer than `time_limit` seconds is treated as unreadable."""
    try:
        async with asyncio.timeout(time_limit):
            if mime_type == DOCX_MIME:
                return await extract_docx_text(data, max_uncompressed)
            return await extract_pdf_text(data, max_pages)
    except TimeoutError as exc:
        raise UnreadableDocument() from exc


__all__ = ["DOCX_MIME", "PDF_MIME", "extract_text"]
