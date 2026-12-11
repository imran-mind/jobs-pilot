from typing import Annotated

from fastapi import APIRouter, Form, Response, UploadFile, status

from app.api.deps import ClockDep, CurrentUser, DbDep, FileStoreDep, SettingsDep, rate_limit
from app.core.errors import NotFoundError
from app.db.repositories.base import to_object_id
from app.db.repositories.documents import DocumentRepository
from app.models.document import Document, DocumentKind
from app.schemas.profile import DocumentOut
from app.services.documents import DocumentService, FileTooLargeError

router = APIRouter(prefix="/documents", tags=["documents"])


def to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id_str,
        kind=doc.kind,
        filename=doc.filename,
        size_bytes=doc.size_bytes,
        parse_status=doc.parse_status,
        parse_error=doc.parse_error,
        parse_summary=doc.parse_summary,
        updated_at=doc.updated_at,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DocumentOut,
    dependencies=[rate_limit("upload")],
)
async def upload_document(
    file: UploadFile,
    kind: Annotated[DocumentKind, Form()],
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    files: FileStoreDep,
    settings: SettingsDep,
) -> DocumentOut:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise FileTooLargeError(settings.max_upload_bytes)
    service = DocumentService(DocumentRepository(db, clock), files, settings.max_upload_bytes)
    doc = await service.upload(user.oid, kind, file.filename, data)
    return to_out(doc)


@router.get("", response_model=list[DocumentOut])
async def list_documents(user: CurrentUser, db: DbDep, clock: ClockDep) -> list[DocumentOut]:
    return [to_out(d) for d in await DocumentRepository(db, clock).list_for_user(user.oid)]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    files: FileStoreDep,
    settings: SettingsDep,
) -> Response:
    oid = to_object_id(document_id)
    if oid is None:
        raise NotFoundError("document")
    service = DocumentService(DocumentRepository(db, clock), files, settings.max_upload_bytes)
    await service.delete(user.oid, oid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
