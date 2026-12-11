"""GridFS wrapper. All file bytes go through here so they can be encrypted at rest."""

from collections.abc import Callable
from typing import Any

from bson import ObjectId
from gridfs import AsyncGridFSBucket
from gridfs.errors import NoFile

from app.core.errors import NotFoundError
from app.db.client import Db

type Transform = Callable[[bytes], bytes]


def _identity(data: bytes) -> bytes:
    return data


class FileStore:
    """put/get/delete on a GridFS bucket with pluggable encrypt/decrypt hooks."""

    def __init__(
        self,
        db: Db,
        bucket: str = "uploads",
        *,
        encrypt: Transform = _identity,
        decrypt: Transform = _identity,
    ) -> None:
        self.bucket = AsyncGridFSBucket(db, bucket_name=bucket)
        self._encrypt = encrypt
        self._decrypt = decrypt

    async def put(
        self, data: bytes, filename: str, metadata: dict[str, Any] | None = None
    ) -> ObjectId:
        return await self.bucket.upload_from_stream(
            filename, self._encrypt(data), metadata=metadata or {}
        )

    async def get(self, file_id: ObjectId) -> bytes:
        try:
            stream = await self.bucket.open_download_stream(file_id)
        except NoFile as exc:
            raise NotFoundError("file") from exc
        return self._decrypt(await stream.read())

    async def get_raw(self, file_id: ObjectId) -> bytes:
        """Stored bytes as-is (encrypted). For tests and diagnostics only."""
        stream = await self.bucket.open_download_stream(file_id)
        return await stream.read()

    async def delete(self, file_id: ObjectId) -> None:
        try:
            await self.bucket.delete(file_id)
        except NoFile:
            return


def make_file_store(db: Db, key: str | None, bucket: str = "uploads") -> FileStore:
    """FileStore that encrypts with Fernet when a key is configured (required in production)."""
    if not key:
        return FileStore(db, bucket)
    from cryptography.fernet import Fernet

    fernet = Fernet(key.encode())
    return FileStore(db, bucket, encrypt=fernet.encrypt, decrypt=fernet.decrypt)
