"""Signed links in emails: one-click feedback, pause and unsubscribe without signing in.

Tokens carry user id, match id (feedback only) and action, signed with SIGNING_SECRET and
valid for `email_link_max_age_days` (14). They grant exactly that one action, nothing else.
Clock-injectable so tests can expire them.
"""

from dataclasses import dataclass
from typing import Any, Literal, cast

from bson import ObjectId
from bson.errors import InvalidId
from itsdangerous import BadSignature, TimestampSigner, URLSafeTimedSerializer

from app.config import Settings
from app.core.clock import Clock
from app.core.errors import AppError

Action = Literal["good_fit", "not_for_me", "applied", "unsubscribe", "pause_week"]
ACTIONS: tuple[Action, ...] = ("good_fit", "not_for_me", "applied", "unsubscribe", "pause_week")
FEEDBACK_ACTIONS = ("good_fit", "not_for_me", "applied")
SALT = "jobpilot.email-link.v1"


class LinkError(AppError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code, message, 400)


@dataclass(frozen=True)
class LinkClaims:
    user_id: ObjectId
    action: Action
    match_id: ObjectId | None = None


def _signer_class(clock: Clock) -> type[TimestampSigner]:
    """itsdangerous stamps tokens with time.time(); use the injected clock instead."""

    class ClockSigner(TimestampSigner):
        def get_timestamp(self) -> int:
            return int(clock.now().timestamp())

    return ClockSigner


class LinkSigner:
    def __init__(self, settings: Settings, clock: Clock) -> None:
        self.max_age = settings.email_link_max_age_days * 86400
        self._s = URLSafeTimedSerializer(
            settings.signing_secret.get_secret_value(), salt=SALT, signer=_signer_class(clock)
        )
        self._clock = clock

    def sign(self, user_id: ObjectId, action: Action, match_id: ObjectId | None = None) -> str:
        payload: dict[str, Any] = {"u": str(user_id), "a": action}
        if match_id is not None:
            payload["m"] = str(match_id)
        return str(self._s.dumps(payload))

    def verify(self, token: str) -> LinkClaims:
        try:
            # Expiry is checked against the injected clock below, not itsdangerous' time.time().
            data, signed_at = self._s.loads(token, max_age=None, return_timestamp=True)
        except BadSignature as exc:
            raise LinkError("invalid_link", "This link is not valid") from exc
        age = self._clock.now().timestamp() - signed_at.timestamp()
        if age > self.max_age:
            raise LinkError("link_expired", "This link has expired")
        try:
            action = data["a"]
            if action not in ACTIONS:
                raise KeyError(action)
            match = ObjectId(data["m"]) if "m" in data else None
            claims = LinkClaims(ObjectId(data["u"]), cast(Action, action), match)
        except (KeyError, TypeError, InvalidId) as exc:
            raise LinkError("invalid_link", "This link is not valid") from exc
        if (claims.action in FEEDBACK_ACTIONS) != (claims.match_id is not None):
            raise LinkError("invalid_link", "This link is not valid")
        return claims
