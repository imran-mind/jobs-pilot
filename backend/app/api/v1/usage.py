"""LLM usage and cost for the signed-in user (S62)."""

from fastapi import APIRouter

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.db.repositories.llm_usage import LlmUsageRepository
from app.schemas.usage import UsageOut, UsageRange
from app.services.usage import usage_for

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageOut)
async def get_usage(
    user: CurrentUser, db: DbDep, clock: ClockDep, range: UsageRange = "month"
) -> UsageOut:
    """AI usage since the start of the user's current month, by graph and model."""
    return await usage_for(
        LlmUsageRepository(db, clock), user.oid, user.timezone, clock.now(), range
    )
