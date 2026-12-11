"""Document text extraction (no LLM)."""

from app.parsing.docx import extract_docx_text
from app.parsing.pdf import extract_pdf_text

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MIME = "application/pdf"


async def extract_text(data: bytes, mime_type: str) -> str:
    if mime_type == DOCX_MIME:
        return await extract_docx_text(data)
    return await extract_pdf_text(data)


__all__ = ["DOCX_MIME", "PDF_MIME", "extract_text"]
