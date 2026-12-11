"""`feedback`: the user's verdict on a match, from the web app or a signed email link."""

from typing import Literal

from app.models.base import MongoModel, PyObjectId

FeedbackKind = Literal["good_fit", "not_for_me", "applied"]
FeedbackReason = Literal[
    "too_junior", "too_senior", "wrong_stack", "wrong_location", "company", "salary", "other"
]
FeedbackChannel = Literal["email", "web"]


class Feedback(MongoModel):
    user_id: PyObjectId
    match_id: PyObjectId
    job_id: PyObjectId
    kind: FeedbackKind
    reason: FeedbackReason | None = None
    note: str | None = None
    channel: FeedbackChannel = "web"
