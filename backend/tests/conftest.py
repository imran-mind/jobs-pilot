"""Shared fixtures: offline settings, FAKE_LLM, fixed clock."""

import os
from datetime import UTC, datetime

import pytest

os.environ.setdefault("FAKE_LLM", "1")
os.environ.setdefault("ENV", "test")
os.environ.setdefault("EMAIL_PROVIDER", "fake")

from app.config import Settings
from app.core.clock import FixedClock

FIXED_NOW = datetime(2026, 12, 11, 2, 30, tzinfo=UTC)  # 08:00 IST


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(FIXED_NOW)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


def make_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "env": "test",
        "fake_llm": True,
        "email_provider": "fake",
        "allowed_emails": ["ravi.menon@example.com", "other.user@example.com"],
        "embedding_dimensions": 64,
        "log_json": False,
        "log_level": "WARNING",
        "file_encryption_key": "kLkG5y8m4dX0O1hD7bN2Z6mY3QeR9tUvWxPzAaBcDeE=",
    }
    if overrides.get("env") == "production":
        base |= {
            "fake_llm": False,
            "session_secret": "s" * 32,
            "signing_secret": "g" * 32,
            "otp_secret": "o" * 32,
        }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]
