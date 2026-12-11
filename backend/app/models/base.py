"""Base for documents persisted in MongoDB.

`PyObjectId` stays an `ObjectId` in Python (so it is stored as one) and serialises to a
string in JSON. Repositories map `_id` <-> `id`.
"""

from datetime import datetime
from typing import Annotated, Any

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, PlainValidator, WithJsonSchema


def _to_object_id(value: Any) -> ObjectId:
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str) and ObjectId.is_valid(value):
        return ObjectId(value)
    raise ValueError(f"not a valid id: {value!r}")


PyObjectId = Annotated[
    ObjectId,
    PlainValidator(_to_object_id),
    PlainSerializer(lambda v: str(v), return_type=str, when_used="json"),
    WithJsonSchema({"type": "string"}),
]


class MongoModel(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, populate_by_name=True)

    id: PyObjectId | None = Field(default=None, alias="_id")
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def oid(self) -> ObjectId:
        if self.id is None:
            raise ValueError("document has no id yet")
        return self.id

    @property
    def id_str(self) -> str:
        return str(self.oid)
