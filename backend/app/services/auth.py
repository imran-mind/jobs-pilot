"""Email + one-time code sign-in (decision 13). No passwords, no OAuth, no magic links."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog
from bson import ObjectId

from app.auth.otp import code_matches, generate_code, hash_code, hash_email
from app.auth.sessions import hash_token, new_token
from app.config import Settings
from app.core.clock import Clock
from app.core.errors import AppError
from app.db.repositories.users import (
    LoginCodeRepository,
    SessionRepository,
    UserRepository,
    normalize_email,
)
from app.email.base import EmailSender
from app.models.user import LoginCode, User
from app.rendering.email import render_email

log = structlog.get_logger(__name__)


class OtpCooldownError(AppError):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            "otp_cooldown",
            "Please wait before requesting another code",
            429,
            {"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )


class RateLimitedError(AppError):
    def __init__(self) -> None:
        super().__init__("rate_limited", "Too many requests. Try again later.", 429)


class OtpInvalidError(AppError):
    def __init__(self, attempts_left: int) -> None:
        super().__init__(
            "otp_invalid", "That code isn't right", 400, {"attempts_left": attempts_left}
        )


class OtpExpiredError(AppError):
    def __init__(self) -> None:
        super().__init__("otp_expired", "This code has expired. Request a new one.", 400)


@dataclass
class SignInResult:
    user: User
    token: str
    next_path: str
    created: bool


def next_path_for(user: User) -> str:
    return "/matches" if user.onboarding_step == "done" else f"/onboarding/{user.onboarding_step}"


class AuthService:
    def __init__(
        self,
        *,
        users: UserRepository,
        sessions: SessionRepository,
        codes: LoginCodeRepository,
        email: EmailSender,
        settings: Settings,
        clock: Clock,
    ) -> None:
        self.users = users
        self.sessions = sessions
        self.codes = codes
        self.email = email
        self.settings = settings
        self.clock = clock

    def is_allowed(self, email: str) -> bool:
        allowed = self.settings.allowed_emails
        return not allowed or email in allowed

    async def request_code(self, raw_email: str, ip: str | None) -> None:
        email = normalize_email(raw_email)
        now = self.clock.now()
        hour_ago = now - timedelta(hours=1)
        if ip and await self.codes.count_since(since=hour_ago, ip=ip) >= (
            self.settings.otp_max_requests_per_ip_hour
        ):
            raise RateLimitedError()
        cooldown = timedelta(seconds=self.settings.otp_resend_cooldown_seconds)
        recent = await self.codes.db["login_requests"].find_one(
            {"email": email, "created_at": {"$gt": now - cooldown}}, sort=[("created_at", -1)]
        )
        if recent is not None:
            created = recent["created_at"]
            assert isinstance(created, datetime)
            retry_after = max(1, int((created + cooldown - now).total_seconds() + 0.999))
            raise OtpCooldownError(retry_after)
        if await self.codes.count_since(since=hour_ago, email=email) >= (
            self.settings.otp_max_requests_per_email_hour
        ):
            raise RateLimitedError()
        await self.codes.log_request(email, ip, now)

        if not self.is_allowed(email):
            log.info("auth.otp.requested", email_hash=hash_email(email), allowed=False)
            return
        code = generate_code()
        await self.codes.replace(
            LoginCode(
                email=email,
                code_hash=hash_code(self.settings.otp_secret.get_secret_value(), email, code),
                expires_at=now + timedelta(minutes=self.settings.otp_ttl_minutes),
                requested_ip=ip,
            )
        )
        rendered = render_email(
            "otp",
            f"Your JobPilot code: {code}",
            code=code,
            ttl_minutes=self.settings.otp_ttl_minutes,
        )
        await self.email.send(email, rendered.subject, rendered.html, rendered.text)
        log.info("auth.otp.requested", email_hash=hash_email(email), allowed=True)

    async def verify_code(self, raw_email: str, code: str, user_agent: str | None) -> SignInResult:
        email = normalize_email(raw_email)
        now = self.clock.now()
        record = await self.codes.latest(email)
        if record is None or record.used_at is not None or record.expires_at <= now:
            raise OtpExpiredError()
        if record.attempts >= self.settings.otp_max_attempts:
            raise OtpExpiredError()
        secret = self.settings.otp_secret.get_secret_value()
        if not code_matches(secret, email, code.strip(), record.code_hash):
            updated = await self.codes.increment_attempts(record.oid)
            attempts = updated.attempts if updated else record.attempts + 1
            left = self.settings.otp_max_attempts - attempts
            if left <= 0:
                raise OtpExpiredError()
            raise OtpInvalidError(left)
        if not await self.codes.mark_used(record.oid, now):
            raise OtpExpiredError()

        user, created = await self.users.get_or_create(email, self.default_timezone())
        fields: dict[str, object] = {"last_sign_in_at": now}
        if user.email_verified_at is None:
            fields["email_verified_at"] = now
        user = await self.users.set_fields(user.oid, fields) or user
        token = await self.create_session(user.oid, user_agent)
        log.info("auth.otp.verified", email_hash=hash_email(email), new_user=created)
        return SignInResult(user=user, token=token, next_path=next_path_for(user), created=created)

    def default_timezone(self) -> str:
        return "Asia/Kolkata"

    async def create_session(self, user_id: ObjectId, user_agent: str | None) -> str:
        token = new_token()
        await self.sessions.create(
            user_id,
            hash_token(token),
            self.clock.now() + timedelta(days=self.settings.session_ttl_days),
            (user_agent or "")[:200] or None,
        )
        return token

    async def user_for_token(self, token: str) -> User | None:
        session = await self.sessions.by_token_hash(hash_token(token))
        if session is None or session.expires_at <= self.clock.now():
            return None
        return await self.users.get(session.user_id)

    async def sign_out(self, token: str) -> None:
        await self.sessions.delete_by_token_hash(hash_token(token))
