from typing import Any

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.document import Document, DocumentKind


class DocumentRepository(BaseRepository[Document]):
    collection_name = "documents"
    model = Document

    async def create(self, doc: Document) -> Document:
        return await self._insert(doc)

    async def get(self, user_id: ObjectId, doc_id: ObjectId) -> Document | None:
        return await self._find_one({"_id": doc_id, "user_id": user_id})

    async def active(self, user_id: ObjectId, kind: DocumentKind) -> Document | None:
        return await self._find_one({"user_id": user_id, "kind": kind})

    async def list_for_user(self, user_id: ObjectId) -> list[Document]:
        docs = await self.coll.find({"user_id": user_id}).sort("kind", -1).to_list()
        return [Document.model_validate(d) for d in docs]

    async def update(self, user_id: ObjectId, doc_id: ObjectId, **fields: Any) -> Document | None:
        return await self._update_one({"_id": doc_id, "user_id": user_id}, fields)

    async def delete(self, user_id: ObjectId, doc_id: ObjectId) -> None:
        await self.coll.delete_one({"_id": doc_id, "user_id": user_id})

    async def delete_for_user(self, user_id: ObjectId) -> list[Document]:
        docs = await self.list_for_user(user_id)
        await self.coll.delete_many({"user_id": user_id})
        return docs
