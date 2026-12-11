from fastapi import APIRouter, status

from app.api.deps import ClockDep, CurrentUser, DbDep, SettingsDep
from app.api.v1.matches import match_oid
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.matches import MatchRepository
from app.schemas.matches import FeedbackIn, FeedbackOut
from app.services.feedback import FeedbackService
from app.services.learning_store import LearningService

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
async def post_feedback(
    body: FeedbackIn, user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
) -> FeedbackOut:
    """Idempotent per (match, kind); a repeat returns the same row with `created: false`.
    'applied' also marks the match applied."""
    service = FeedbackService(
        FeedbackRepository(db, clock),
        MatchRepository(db, clock),
        LearningService(db, clock, settings),
    )
    row, created = await service.record(
        user.oid, match_oid(body.match_id), body.kind, reason=body.reason, note=body.note
    )
    return FeedbackOut(
        id=row.id_str,
        match_id=str(row.match_id),
        kind=row.kind,
        reason=row.reason,
        note=row.note,
        created=created,
    )
