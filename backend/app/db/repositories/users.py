from datetime import datetime
from typing import Any

from bson import ObjectId

from app.db.repositories.base import BaseRepository
from app.models.user import LoginCode, Session, User


def normalize_email(email: str) -> str:
    return email.strip().lower()


class UserRepository(BaseRepository[User]):
    collection_name = "users"
    model = User

    async def get(self, user_id: ObjectId) -> User | None:
        return await self._find_one({"_id": user_id})

    async def by_email(self, email: str) -> User | None:
        return await self._find_one({"email": normalize_email(email)})

    async def get_or_create(self, email: str, timezone: str) -> tuple[User, bool]:
        email = normalize_email(email)
        existing = await self.by_email(email)
        if existing:
            return existing, False
        return await self._insert(User(email=email, timezone=timezone)), True

    async def update(self, user_id: ObjectId, **fields: Any) -> User | None:
        return await self._update_one({"_id": user_id}, fields)

    async def set_fields(self, user_id: ObjectId, fields: dict[str, Any]) -> User | None:
        return await self._update_one({"_id": user_id}, fields)

    async def active_users(self) -> list[User]:
        docs = await self.coll.find({"agent.status": {"$in": ["active", "paused"]}}).to_list()
        return [User.model_validate(d) for d in docs]

    async def delete(self, user_id: ObjectId) -> None:
        await self.coll.delete_one({"_id": user_id})

    # ---- digest scheduling (worker; these span users by design) ----

    async def due_for_digest(self, now: datetime, limit: int = 50) -> list[User]:
        docs = (
            await self.coll.find({"agent.status": "active", "agent.next_run_at": {"$lte": now}})
            .sort("agent.next_run_at", 1)
            .limit(limit)
            .to_list()
        )
        return [User.model_validate(d) for d in docs]

    async def claim_digest_run(
        self, user_id: ObjectId, expected_run_at: datetime, next_fields: dict[str, Any]
    ) -> bool:
        """Atomically move a due user to their next slot. Only one worker wins the claim."""
        result = await self.coll.update_one(
            {"_id": user_id, "agent.status": "active", "agent.next_run_at": expected_run_at},
            {"$set": {**next_fields, "updated_at": self.clock.now()}},
        )
        return result.modified_count == 1

    async def expired_pauses(self, now: datetime) -> list[User]:
        docs = await self.coll.find(
            {"agent.status": "paused", "agent.paused_until": {"$ne": None, "$lte": now}}
        ).to_list()
        return [User.model_validate(d) for d in docs]


class SessionRepository(BaseRepository[Session]):
    collection_name = "sessions"
    model = Session

    async def create(
        self, user_id: ObjectId, token_hash: str, expires_at: datetime, user_agent: str | None
    ) -> Session:
        return await self._insert(
            Session(
                user_id=user_id, token_hash=token_hash, expires_at=expires_at, user_agent=user_agent
            )
        )

    async def by_token_hash(self, token_hash: str) -> Session | None:
        return await self._find_one({"token_hash": token_hash})

    async def delete_by_token_hash(self, token_hash: str) -> None:
        await self.coll.delete_one({"token_hash": token_hash})

    async def delete_for_user(self, user_id: ObjectId) -> None:
        await self.coll.delete_many({"user_id": user_id})


class LoginCodeRepository(BaseRepository[LoginCode]):
    collection_name = "login_codes"
    model = LoginCode

    async def latest(self, email: str) -> LoginCode | None:
        doc = await self.coll.find_one({"email": normalize_email(email)}, sort=[("created_at", -1)])
        return self._load(doc)

    async def replace(self, code: LoginCode) -> LoginCode:
        """At most one code per email: a new request removes earlier ones."""
        await self.coll.delete_many({"email": code.email})
        return await self._insert(code)

    async def count_since(
        self, *, since: datetime, email: str | None = None, ip: str | None = None
    ) -> int:
        """Counts requests (including replaced ones are gone, so we keep a request log)."""
        query: dict[str, Any] = {"created_at": {"$gte": since}}
        if email:
            query["email"] = email
        if ip:
            query["ip"] = ip
        return await self.db["login_requests"].count_documents(query)

    async def log_request(self, email: str, ip: str | None, at: datetime) -> None:
        await self.db["login_requests"].insert_one({"email": email, "ip": ip, "created_at": at})

    async def increment_attempts(self, code_id: ObjectId) -> LoginCode | None:
        doc = await self.coll.find_one_and_update(
            {"_id": code_id}, {"$inc": {"attempts": 1}}, return_document=True
        )
        return self._load(doc)

    async def mark_used(self, code_id: ObjectId, at: datetime) -> bool:
        result = await self.coll.update_one(
            {"_id": code_id, "used_at": None}, {"$set": {"used_at": at}}
        )
        return result.modified_count == 1

    async def delete_for_email(self, email: str) -> None:
        await self.coll.delete_many({"email": email})
        await self.db["login_requests"].delete_many({"email": email})
