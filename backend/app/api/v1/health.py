from fastapi import APIRouter, Request

from app.db.client import ping
from app.schemas.health import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health(request: Request) -> HealthOut:
    db = getattr(request.app.state, "db", None)
    db_status = "unknown" if db is None else ("ok" if await ping(db) else "down")
    return HealthOut(status="ok", db=db_status, version=request.app.state.settings.version)
