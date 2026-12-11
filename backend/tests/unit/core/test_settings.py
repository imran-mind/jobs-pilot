import pytest
from pydantic import ValidationError

from app.config import Settings

pytestmark = pytest.mark.unit


def test_settings_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MONGODB_DB", "from_env")
    monkeypatch.setenv("ALLOWED_EMAILS", "Ravi.Menon@example.com, a@b.co")
    monkeypatch.setenv("OTP_TTL_MINUTES", "15")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.mongodb_db == "from_env"
    assert s.allowed_emails == ["ravi.menon@example.com", "a@b.co"]
    assert s.otp_ttl_minutes == 15


def test_settings_fail_clearly_on_invalid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTP_TTL_MINUTES", "ten")
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)  # type: ignore[call-arg]
    assert "otp_ttl_minutes" in str(exc.value)


def test_settings_reject_unknown_env_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "staging")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_production_refuses_dev_secrets_and_fake_llm() -> None:
    from pydantic import SecretStr

    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, env="production")  # type: ignore[call-arg]
    assert "session_secret, signing_secret, otp_secret" in str(exc.value)
    real = {k: SecretStr("x" * 32) for k in ("session_secret", "signing_secret", "otp_secret")}
    assert Settings(_env_file=None, env="production", fake_llm=False, **real).env == "production"  # type: ignore[call-arg, arg-type]
    with pytest.raises(ValidationError, match="FAKE_LLM"):
        Settings(_env_file=None, env="production", fake_llm=True, **real)  # type: ignore[call-arg, arg-type]
