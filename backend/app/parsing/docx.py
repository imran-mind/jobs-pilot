"""DOCX text extraction with python-docx, including tables, in document order."""

import asyncio
import io
import zipfile

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.parsing.errors import NoExtractableText, UnreadableDocument
from app.parsing.text import normalize_text

MAX_ENTRIES = 2000
MAX_RATIO = 200  # uncompressed / compressed, per entry


def check_zip_safe(data: bytes, max_uncompressed: int) -> None:
    """Refuse zip bombs before python-docx inflates anything."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
    except zipfile.BadZipFile as exc:
        raise UnreadableDocument() from exc
    if len(infos) > MAX_ENTRIES:
        raise UnreadableDocument()
    total = 0
    for info in infos:
        total += info.file_size
        ratio = info.file_size / max(info.compress_size, 1)
        if total > max_uncompressed or (info.file_size > 1_000_000 and ratio > MAX_RATIO):
            raise UnreadableDocument()


def extract_docx_text_sync(data: bytes, max_uncompressed: int = 50 * 1024 * 1024) -> str:
    check_zip_safe(data, max_uncompressed)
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


async def extract_docx_text(data: bytes, max_uncompressed: int = 50 * 1024 * 1024) -> str:
    return await asyncio.to_thread(extract_docx_text_sync, data, max_uncompressed)
