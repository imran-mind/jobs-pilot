"""What the agent learned from feedback (S66): per-user scoring weights and exclusion
suggestions the user confirms."""

from datetime import datetime
from typing import Literal

from app.models.base import MongoModel, PyObjectId

SuggestionKind = Literal["exclude_company", "exclude_industry"]
SuggestionStatus = Literal["pending", "accepted", "dismissed"]


class ScoringProfile(MongoModel):
    """One per user. `weights` replace the defaults in matching while `active`."""

    user_id: PyObjectId
    weights: dict[str, float]
    deltas: dict[str, float] = {}
    explanations: list[str] = []
    feedback_used: int = 0
    active: bool = False


class Suggestion(MongoModel):
    user_id: PyObjectId
    kind: SuggestionKind
    value: str
    key: str  # normalised value; unique per (user, kind) so a dismissed one never returns
    evidence: int = 1
    message: str
    status: SuggestionStatus = "pending"
    decided_at: datetime | None = None
