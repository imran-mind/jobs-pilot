"""Digest history (S57): past emails and what was in them."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ClockDep, CurrentUser, DbDep
from app.api.v1.matches import ServiceDep
from app.core.errors import NotFoundError
from app.db.repositories.base import to_object_id
from app.db.repositories.digests import DigestRepository
from app.db.repositories.matches import MatchRepository
from app.models.digest import Digest
from app.schemas.digests import DigestDetailOut, DigestOut, DigestPageOut

router = APIRouter(prefix="/digests", tags=["digests"])


def digest_out(d: Digest) -> DigestOut:
    return DigestOut(
        id=d.id_str,
        digest_date=d.digest_date,
        status=d.status,
        sent_at=d.sent_at,
        match_count=len(d.match_ids) if d.status == "sent" else 0,
        jobs_checked=d.jobs_checked,
        threshold=d.threshold,
    )


@router.get("", response_model=DigestPageOut)
async def list_digests(
    user: CurrentUser,
    db: DbDep,
    clock: ClockDep,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DigestPageOut:
    """Newest first."""
    page = await DigestRepository(db, clock).page(user.oid, cursor, limit)
    return DigestPageOut(items=[digest_out(d) for d in page.items], next_cursor=page.next_cursor)


@router.get("/{digest_id}", response_model=DigestDetailOut)
async def get_digest(
    digest_id: str, user: CurrentUser, db: DbDep, clock: ClockDep, service: ServiceDep
) -> DigestDetailOut:
    oid = to_object_id(digest_id)
    digest = await DigestRepository(db, clock).get(user.oid, oid) if oid else None
    if digest is None:
        raise NotFoundError("digest")
    matches = await MatchRepository(db, clock).get_many(user.oid, digest.match_ids)
    cards = await service.cards(user.oid, matches)
    return DigestDetailOut(**digest_out(digest).model_dump(), matches=cards)
