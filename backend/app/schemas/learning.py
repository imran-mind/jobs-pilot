from datetime import datetime

from pydantic import BaseModel

from app.models.learning import SuggestionKind, SuggestionStatus


class LearningOut(BaseModel):
    active: bool
    feedback_used: int
    min_feedback: int
    weights: dict[str, float]
    defaults: dict[str, float]
    deltas: dict[str, float]
    explanations: list[str]


class SuggestionOut(BaseModel):
    id: str
    kind: SuggestionKind
    value: str
    evidence: int
    message: str
    status: SuggestionStatus
    created_at: datetime | None = None
