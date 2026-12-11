"""What the agent learned from feedback, and exclusion suggestions to confirm (S66)."""

from fastapi import APIRouter, Response, status

from app.api.deps import ClockDep, CurrentUser, DbDep, SettingsDep
from app.core.errors import NotFoundError
from app.db.repositories.base import to_object_id
from app.db.repositories.learning import ScoringProfileRepository
from app.models.learning import Suggestion, SuggestionStatus
from app.schemas.learning import LearningOut, SuggestionOut
from app.services import learning
from app.services.learning_store import LearningService, default_weights

router = APIRouter(tags=["learning"])


def suggestion_out(s: Suggestion) -> SuggestionOut:
    return SuggestionOut(
        id=s.id_str,
        kind=s.kind,
        value=s.value,
        evidence=s.evidence,
        message=s.message,
        status=s.status,
        created_at=s.created_at,
    )


@router.get("/learning", response_model=LearningOut)
async def get_learning(
    user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
) -> LearningOut:
    """Learned scoring weights (bounded ±10 pts per component) and why they changed."""
    defaults = learning.as_dict(default_weights(settings))
    profile = await ScoringProfileRepository(db, clock).get(user.oid)
    active = bool(profile and profile.active)
    return LearningOut(
        active=active,
        feedback_used=profile.feedback_used if profile else 0,
        min_feedback=learning.MIN_FEEDBACK,
        weights=profile.weights if profile and active else defaults,
        defaults=defaults,
        deltas=profile.deltas if profile and active else dict.fromkeys(defaults, 0.0),
        explanations=profile.explanations if profile and active else [],
    )


@router.delete("/learning", status_code=status.HTTP_204_NO_CONTENT)
async def reset_learning(
    user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
) -> Response:
    """Go back to the default weights. Feedback is kept; new feedback starts learning again."""
    await LearningService(db, clock, settings).reset(user.oid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/suggestions", response_model=list[SuggestionOut])
async def list_suggestions(
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
    status: SuggestionStatus | None = "pending",
) -> list[SuggestionOut]:
    rows = await LearningService(db, clock, settings).suggestions.list(user.oid, status)
    return [suggestion_out(s) for s in rows]


async def _decide(
    suggestion_id: str,
    accept: bool,
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    settings: SettingsDep,
) -> SuggestionOut:
    oid = to_object_id(suggestion_id)
    if oid is None:
        raise NotFoundError("suggestion")
    decided = await LearningService(db, clock, settings).decide(user.oid, oid, accept)
    return suggestion_out(decided)


@router.post("/suggestions/{suggestion_id}/accept", response_model=SuggestionOut)
async def accept_suggestion(
    suggestion_id: str, user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
) -> SuggestionOut:
    """Adds the company or industry to the user's exclusions (a hard filter from now on)."""
    return await _decide(suggestion_id, True, user, db, clock, settings)


@router.post("/suggestions/{suggestion_id}/dismiss", response_model=SuggestionOut)
async def dismiss_suggestion(
    suggestion_id: str, user: CurrentUser, db: DbDep, clock: ClockDep, settings: SettingsDep
) -> SuggestionOut:
    """Never suggest this one again."""
    return await _decide(suggestion_id, False, user, db, clock, settings)
