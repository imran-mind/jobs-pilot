import io
import json
import os

import pytest
import structlog
from langchain_core.tracers.langchain import LangChainTracer
from pydantic import SecretStr

from app.config import Settings
from app.core.logging import configure_logging
from app.core.redact import redact_processor, redact_text
from app.core.tracing import hash_user_id, observability_callbacks, scrub_metadata

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _restore_tracing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # observability_callbacks() writes these; monkeypatch puts the originals back.
    for flag in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
        monkeypatch.setenv(flag, "false")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("code sent to ravi.menon@example.com", "code sent to [email]"),
        ("call +91 98765 43210 now", "call [phone] now"),
        ("US (415) 555-0142 ok", "US [phone] ok"),
        ("tel 9876543210.", "tel [phone]."),
    ],
)
def test_redacts_emails_and_phones(raw: str, clean: str) -> None:
    assert redact_text(raw) == clean


@pytest.mark.parametrize(
    "keep",
    [
        "run 6756a1b2c3d4e5f601234567 done",  # ObjectId
        "2026-12-11T02:30:00.123456Z",
        "digest due 2026-12-11 08:00 IST",
        "matched 412 jobs in 1234 ms",
        "request 0f1e2d3c4b5a69788796a5b4c3d2e1f0",
        "salary 2500000",
    ],
)
def test_leaves_ids_dates_and_numbers_alone(keep: str) -> None:
    assert redact_text(keep) == keep


def test_processor_scrubs_nested_values_and_exceptions() -> None:
    event = {
        "event": "otp.sent",
        "to": "ravi.menon@example.com",
        "ctx": {"phones": ["+91 98765 43210"], "count": 3},
        "error": ValueError("bad address ravi@example.com"),
    }
    out = redact_processor(None, "info", event)
    assert out["to"] == "[email]"
    assert out["ctx"] == {"phones": ["[phone]"], "count": 3}
    assert out["error"] == "ValueError: bad address [email]"


def test_configured_logger_never_prints_an_email(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = io.StringIO()
    configure_logging(Settings(env="test", log_json=True, log_level="info"))
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=buf))
    structlog.get_logger().info("auth.otp_sent", email="ravi.menon@example.com")
    line = buf.getvalue().strip()
    assert "ravi.menon" not in line
    assert json.loads(line)["email"] == "[email]"
    structlog.reset_defaults()


def test_tracing_is_off_by_default_and_env_tracer_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    assert observability_callbacks(Settings()) == []
    # Even with only the flag (no key), nothing is traced.
    assert observability_callbacks(Settings(langsmith_tracing=True)) == []
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_tracing_on_hashes_user_id(monkeypatch: pytest.MonkeyPatch) -> None:
    import langsmith

    made: dict[str, object] = {}

    class FakeClient(langsmith.Client):  # no network in unit tests
        def __init__(self, **kwargs: object) -> None:
            made.update(kwargs)

    monkeypatch.setattr(langsmith, "Client", FakeClient)
    settings = Settings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("ls-test"),
        signing_secret=SecretStr("s3cret"),
    )
    callbacks = observability_callbacks(settings)
    assert len(callbacks) == 1 and isinstance(callbacks[0], LangChainTracer)
    assert callbacks[0].project_name == "jobpilot"
    hide = made["hide_metadata"]
    assert callable(hide) and "user_id" not in hide({"user_id": "u1"})

    meta = scrub_metadata(
        {"user_id": "6756a1b2c3d4e5f601234567", "run_id": "r1", "graph": "matching"}, "s3cret"
    )
    assert "user_id" not in meta
    assert meta == {
        "user_hash": hash_user_id("6756a1b2c3d4e5f601234567", "s3cret"),
        "run_id": "r1",
        "graph": "matching",
    }
    assert len(meta["user_hash"]) == 16
    assert hash_user_id("a", "k1") != hash_user_id("a", "k2")
