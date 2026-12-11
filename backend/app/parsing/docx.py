"""DOCX text extraction with python-docx, including tables, in document order."""

import asyncio
import io

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsing.errors import NoExtractableText, UnreadableDocument
from app.parsing.text import normalize_text


def extract_docx_text_sync(data: bytes) -> str:
    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:
        raise UnreadableDocument() from exc
    lines: list[str] = []
    for block in doc.element.body.iterchildren():
        tag = block.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(block, doc)
            text = para.text
            style = (para.style.name if para.style is not None else "") or ""
            if "List" in style and text.strip():
                text = "• " + text
            lines.append(text)
        elif tag == "tbl":
            table = Table(block, doc)
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    lines.append(" | ".join(dict.fromkeys(cells)))
    text = normalize_text("\n".join(lines))
    if not text:
        raise NoExtractableText()
    return text


async def extract_docx_text(data: bytes) -> str:
    return await asyncio.to_thread(extract_docx_text_sync, data)
