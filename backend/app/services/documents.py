"""Uploads: validation (size, sniffed type), dedupe by hash, replace-by-kind."""

import hashlib
import re

import filetype
from bson import ObjectId

from app.core.errors import AppError, NotFoundError
from app.db.files import FileStore
from app.db.repositories.documents import DocumentRepository
from app.models.document import Document, DocumentKind
from app.parsing import DOCX_MIME, PDF_MIME

ALLOWED = {"resume": {PDF_MIME, DOCX_MIME}, "linkedin_pdf": {PDF_MIME}}
LINKEDIN_URL = re.compile(
    r"^https?://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]{3,100}/?$"
)


class FileTooLargeError(AppError):
    def __init__(self, limit: int) -> None:
        super().__init__(
            "file_too_large", f"Files must be {limit // (1024 * 1024)} MB or smaller", 413
        )


class UnsupportedFileTypeError(AppError):
    def __init__(self, kind: DocumentKind) -> None:
        allowed = "PDF or DOCX" if kind == "resume" else "PDF"
        super().__init__("unsupported_file_type", f"Please upload a {allowed} file", 415)


def sniff_mime(data: bytes) -> str | None:
    kind = filetype.guess(data)
    if kind is None:
        return None
    if kind.mime == "application/pdf":
        return PDF_MIME
    if kind.extension == "docx" or kind.mime == DOCX_MIME:
        return DOCX_MIME
    if kind.mime == "application/zip" and b"word/document.xml" in data[:200_000]:
        return DOCX_MIME
    return str(kind.mime)


def safe_filename(name: str | None) -> str:
    base = (name or "upload").replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip() or "upload"
    return base[:120]


def normalize_linkedin_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    if not LINKEDIN_URL.match(url):
        raise AppError(
            "invalid_linkedin_url",
            "Use your public profile link, like linkedin.com/in/your-name",
            422,
        )
    return url.rstrip("/")


class DocumentService:
    def __init__(self, repo: DocumentRepository, files: FileStore, max_bytes: int) -> None:
        self.repo = repo
        self.files = files
        self.max_bytes = max_bytes

    async def upload(
        self, user_id: ObjectId, kind: DocumentKind, filename: str | None, data: bytes
    ) -> Document:
        if len(data) > self.max_bytes:
            raise FileTooLargeError(self.max_bytes)
        mime = sniff_mime(data)
        if mime not in ALLOWED[kind]:
            raise UnsupportedFileTypeError(kind)
        digest = hashlib.sha256(data).hexdigest()
        existing = await self.repo.active(user_id, kind)
        if existing and existing.sha256 == digest:
            return existing
        gridfs_id = await self.files.put(
            data, safe_filename(filename), {"user_id": str(user_id), "kind": kind}
        )
        doc = await self.repo.create(
            Document(
                user_id=user_id,
                kind=kind,
                filename=safe_filename(filename),
                mime_type=mime,
                size_bytes=len(data),
                gridfs_id=gridfs_id,
                sha256=digest,
            )
        )
        if existing:
            await self.files.delete(existing.gridfs_id)
            await self.repo.delete(user_id, existing.oid)
        return doc

    async def delete(self, user_id: ObjectId, doc_id: ObjectId) -> None:
        doc = await self.repo.get(user_id, doc_id)
        if doc is None:
            raise NotFoundError("document")
        await self.files.delete(doc.gridfs_id)
        await self.repo.delete(user_id, doc.oid)

    async def read_bytes(self, doc: Document) -> bytes:
        return await self.files.get(doc.gridfs_id)
