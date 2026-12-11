from bson import ObjectId

from app.models.base import MongoModel, PyObjectId


class LlmUsage(MongoModel):
    user_id: PyObjectId | None = None
    run_id: PyObjectId | None = None
    graph: str | None = None
    node: str | None = None
    prompt_id: str | None = None
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0


__all__ = ["LlmUsage", "ObjectId"]
