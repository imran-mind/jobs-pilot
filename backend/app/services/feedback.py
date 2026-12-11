"""Feedback on matches, from the web app or a signed email link (rule: user_id on everything)."""

from bson import ObjectId

from app.core.errors import NotFoundError
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.matches import MatchRepository
from app.models.feedback import Feedback, FeedbackChannel, FeedbackKind, FeedbackReason


class FeedbackService:
    def __init__(self, feedback: FeedbackRepository, matches: MatchRepository) -> None:
        self.feedback = feedback
        self.matches = matches

    async def record(
        self,
        user_id: ObjectId,
        match_id: ObjectId,
        kind: FeedbackKind,
        *,
        reason: FeedbackReason | None = None,
        note: str | None = None,
        channel: FeedbackChannel = "web",
    ) -> tuple[Feedback, bool]:
        """Idempotent per (match, kind). 'applied' also marks the match applied."""
        match = await self.matches.get(user_id, match_id)
        if match is None:
            raise NotFoundError("match")
        row, created = await self.feedback.record(
            Feedback(
                user_id=user_id,
                match_id=match_id,
                job_id=match.job_id,
                kind=kind,
                reason=reason,
                note=note.strip() if note else None,
                channel=channel,
            )
        )
        if kind == "applied" and match.status != "applied":
            await self.matches.set_status(user_id, match_id, "applied")
        return row, created
