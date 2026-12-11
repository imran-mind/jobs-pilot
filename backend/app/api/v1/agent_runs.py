from fastapi import APIRouter

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.core.errors import NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.base import to_object_id
from app.schemas.agent_runs import AgentRunOut

router = APIRouter(prefix="/agent-runs", tags=["agent_runs"])


@router.get("/{run_id}", response_model=AgentRunOut)
async def get_agent_run(run_id: str, user: CurrentUser, db: DbDep, clock: ClockDep) -> AgentRunOut:
    oid = to_object_id(run_id)
    run = await AgentRunRepository(db, clock).get_for_user(oid, user.oid) if oid else None
    if run is None:
        raise NotFoundError("run")
    return AgentRunOut.from_run(run)
