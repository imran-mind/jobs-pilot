"""Delete means delete (rule 7), and export covers every section (S59)."""

import importlib
import json
import pkgutil
from typing import Any

import pytest
from bson import ObjectId
from langgraph.checkpoint.memory import InMemorySaver

import app.db.repositories as repos_pkg
from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.db.files import make_file_store
from app.db.indexes import INDEXES
from app.db.repositories.account_data import AccountDataRepository
from app.db.repositories.base import BaseRepository
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.feedback import FeedbackRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.users import UserRepository
from app.db.user_data import (
    CHECKPOINT_COLLECTIONS,
    EMAIL_COLLECTIONS,
    NOT_USER_DATA,
    USER_COLLECTIONS,
)
from app.models.document import Document
from app.models.feedback import Feedback
from app.services.account_data import AccountDataService
from tests.integration.digest.test_digest_graph import active_ravi, run
from tests.integration.matching.conftest import RaviFactory

pytestmark = pytest.mark.integration

REGISTERED = (
    {c.name for c in USER_COLLECTIONS} | set(EMAIL_COLLECTIONS) | set(CHECKPOINT_COLLECTIONS)
)


class FakeScheduler:
    def __init__(self) -> None:
        self.unscheduled: list[ObjectId] = []

    async def schedule_user(self, user_id: ObjectId) -> None:
        pass

    async def unschedule_user(self, user_id: ObjectId) -> None:
        self.unscheduled.append(user_id)


async def seed_everything(deps: Deps, make_ravi: RaviFactory) -> tuple[ObjectId, str]:
    """A user with data in every collection, made through the real code paths where we can."""
    uid = await active_ravi(deps, make_ravi, tailor_top_k=1)
    user = await UserRepository(deps.db, deps.clock).get(uid)
    assert user is not None
    runner = AgentRunner(deps, InMemorySaver())
    result = await run(runner, uid)  # matches, digests, tailored resumes + files, agent_runs
    assert result.status == "succeeded", result.error

    uploads = make_file_store(deps.db, None, "uploads")
    gid = await uploads.put(b"%PDF-1.4 ravi", "ravi.pdf", {"user_id": str(uid), "kind": "resume"})
    await DocumentRepository(deps.db, deps.clock).create(
        Document(
            user_id=uid,
            kind="resume",
            filename="ravi.pdf",
            mime_type="application/pdf",
            size_bytes=13,
            gridfs_id=gid,
            sha256="x",
        )
    )
    match = (await MatchRepository(deps.db, deps.clock).list_for_user(uid))[0]
    await FeedbackRepository(deps.db, deps.clock).record(
        Feedback(
            user_id=uid, match_id=match.oid, job_id=match.job_id, kind="good_fit", channel="web"
        )
    )
    db = deps.db
    await db["sessions"].insert_one(
        {"user_id": uid, "token_hash": f"h{uid}", "expires_at": deps.clock.now()}
    )
    await db["llm_usage"].insert_one({"user_id": uid, "graph": "tailoring", "cost_usd": 0.01})
    await db["jobs"].insert_one(
        {"source": "user_submitted", "source_job_id": f"{uid}:x", "submitted_by": uid}
    )
    await db["checkpoints"].insert_one({"thread_id": str(result.oid), "checkpoint": "…"})
    await db["checkpoint_writes"].insert_one({"thread_id": str(result.oid), "task_id": "t"})
    await db["login_codes"].insert_one({"email": user.email, "code_hash": "c"})
    await db["login_requests"].insert_one({"email": user.email, "ip": "203.0.113.9"})
    return uid, user.email


def _contains(value: Any, needles: set[Any]) -> bool:
    if isinstance(value, dict):
        return any(_contains(v, needles) for v in value.values())
    if isinstance(value, list):
        return any(_contains(v, needles) for v in value)
    if isinstance(value, ObjectId | str):
        return value in needles
    return False


async def holders(deps: Deps, uid: ObjectId, email: str) -> dict[str, int]:
    """Every collection with a document mentioning the user (id as ObjectId/str, email,
    or one of their run ids as a checkpoint thread)."""
    runs = {str(r["_id"]) async for r in deps.db["agent_runs"].find({"user_id": uid})}
    needles: set[Any] = {uid, str(uid), email} | runs
    found: dict[str, int] = {}
    for name in await deps.db.list_collection_names():
        async for doc in deps.db[name].find({}):
            if _contains(doc, needles):
                found[name] = found.get(name, 0) + 1
    return found


async def test_delete_removes_everything_of_one_user_only(
    pool_deps: Deps, make_ravi: RaviFactory
) -> None:
    ravi, ravi_email = await seed_everything(pool_deps, make_ravi)
    other, other_email = await seed_everything(pool_deps, make_ravi)

    before = await holders(pool_deps, ravi, ravi_email)
    other_before = await holders(pool_deps, other, other_email)
    assert set(before) - REGISTERED == set(), "user data in an unregistered collection"
    # Everything we expect really was seeded, so the check below means something.
    assert {
        "users",
        "matches",
        "tailored_resumes",
        "resumes.files",
        "uploads.files",
        "digests",
        "feedback",
        "agent_runs",
        "checkpoints",
        "login_codes",
        "jobs",
    } <= set(before)

    scheduler = FakeScheduler()
    service = AccountDataService(AccountDataRepository(pool_deps.db, pool_deps.clock), scheduler)
    user = await UserRepository(pool_deps.db, pool_deps.clock).get(ravi)
    assert user is not None
    await service.delete(user)

    assert await holders(pool_deps, ravi, ravi_email) == {}
    assert scheduler.unscheduled == [ravi]
    # No orphaned GridFS chunks, and the other user's data is untouched.
    for bucket in ("uploads", "resumes"):
        file_ids = {f["_id"] async for f in pool_deps.db[f"{bucket}.files"].find({})}
        chunk_files = {c["files_id"] async for c in pool_deps.db[f"{bucket}.chunks"].find({})}
        assert chunk_files == file_ids and file_ids
    assert await holders(pool_deps, other, other_email) == other_before


async def test_export_has_every_section(pool_deps: Deps, make_ravi: RaviFactory) -> None:
    uid, _ = await seed_everything(pool_deps, make_ravi)
    repo = AccountDataRepository(pool_deps.db, pool_deps.clock)
    data = json.loads("".join([chunk async for chunk in repo.export(uid)]))
    sections = {c.export_as for c in USER_COLLECTIONS if c.export_as}
    assert sections <= set(data)
    assert data["user"]["name"] == "Ravi Menon"
    assert data["preferences"][0]["match_threshold"] == 60
    assert data["profile"] and data["profile_versions"] and data["documents"]
    assert data["matches"][0]["job"]["title"]
    assert data["tailored_resumes"][0]["content"]["experiences"]
    assert data["feedback"][0]["kind"] == "good_fit" and data["digests"][0]["status"] == "sent"
    text = json.dumps(data)
    assert '"embedding"' not in text and "token_hash" not in text and "gridfs_id" not in text


def test_every_user_owned_collection_is_registered() -> None:
    """Static guard: any repository model with a user_id, or any index on user_id."""
    for mod in pkgutil.iter_modules(repos_pkg.__path__):
        importlib.import_module(f"{repos_pkg.__name__}.{mod.name}")
    owned = {
        cls.collection_name
        for cls in _subclasses(BaseRepository)
        if cls.__module__.startswith("app.")  # not test-only repositories
        and getattr(cls, "model", None) is not None
        and ({"user_id", "submitted_by"} & set(cls.model.model_fields))
    }
    owned |= {
        spec.collection
        for spec in INDEXES
        if any(key in {"user_id", "submitted_by"} for key, _ in spec.keys)
    }
    missing = owned - REGISTERED - set(NOT_USER_DATA)
    assert missing == set(), f"register these in app/db/user_data.py: {missing}"


def _subclasses(cls: type) -> set[type]:
    out = set()
    for sub in cls.__subclasses__():
        out |= {sub} | _subclasses(sub)
    return out
