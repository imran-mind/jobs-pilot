import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.cli.doctor import Check, config_checks, format_report
from app.config import Settings

pytestmark = pytest.mark.unit

GOOD = {
    "env": "production",
    "fake_llm": False,
    "anthropic_api_key": SecretStr("sk-ant"),
    "voyage_api_key": SecretStr("pa-v"),
    "session_secret": SecretStr("a" * 32),
    "signing_secret": SecretStr("b" * 32),
    "otp_secret": SecretStr("c" * 32),
    "allowed_emails": ["ravi.menon@example.com"],
    "file_encryption_key": SecretStr(Fernet.generate_key().decode()),
    "app_base_url": "https://jobpilot.example.com",
    "email_provider": "resend",
    "resend_api_key": SecretStr("re_x"),
    "email_from": "JobPilot <digest@jobpilot.example.com>",
    "job_sources": ["greenhouse", "lever"],
}


def settings(**over: object) -> Settings:
    return Settings(_env_file=None, **(GOOD | over))  # type: ignore[call-arg, arg-type]


def by_name(checks: list[Check], name: str) -> list[Check]:
    return [c for c in checks if c.name == name]


def test_ready_production_config_has_no_problems() -> None:
    checks = config_checks(settings())
    assert [c for c in checks if c.status != "ok"] == []


@pytest.mark.parametrize(
    ("over", "name", "status", "says", "fix"),
    [
        (
            {"anthropic_api_key": None},
            "llm",
            "fail",
            "ANTHROPIC_API_KEY is not set",
            "ANTHROPIC_API_KEY",
        ),
        ({"voyage_api_key": None}, "llm", "fail", "VOYAGE_API_KEY is not set", "VOYAGE_API_KEY"),
        ({"allowed_emails": []}, "sign-in", "fail", "nobody can sign in", "ALLOWED_EMAILS"),
        ({"file_encryption_key": None}, "uploads", "fail", "not set", "Fernet.generate_key"),
        (
            {"file_encryption_key": SecretStr("nope")},
            "uploads",
            "fail",
            "not a valid Fernet key",
            "generate",
        ),
        (
            {"app_base_url": "http://x.example.com"},
            "app url",
            "fail",
            "http://x.example.com",
            "https://",
        ),
        ({"resend_api_key": None}, "email", "fail", "RESEND_API_KEY is empty", "RESEND_API_KEY"),
        (
            {"email_from": "JobPilot <digest@jobpilot.local>"},
            "email",
            "fail",
            "jobpilot.local",
            "verified domain",
        ),
        ({"email_provider": "mailpit"}, "email", "fail", "Mailpit", "EMAIL_PROVIDER=resend"),
        (
            {"job_sources": ["adzuna"]},
            "sources",
            "warn",
            "ADZUNA_APP_ID/KEY are missing",
            "developer.adzuna.com",
        ),
        (
            {"langsmith_tracing": True},
            "tracing",
            "warn",
            "no LANGSMITH_API_KEY",
            "LANGSMITH_TRACING=false",
        ),
    ],
)
def test_reports_each_missing_setting_with_a_fix(
    over: dict[str, object], name: str, status: str, says: str, fix: str
) -> None:
    found = [c for c in by_name(config_checks(settings(**over)), name) if c.status != "ok"]
    assert found, f"no {name} problem reported"
    assert found[0].status == status
    assert says in found[0].detail
    assert fix in found[0].fix


def test_development_is_lenient_about_dev_secrets_and_mailpit() -> None:
    dev = Settings(
        _env_file=None,
        fake_llm=True,
        email_provider="mailpit",
        allowed_emails=["ravi.menon@example.com"],
    )  # type: ignore[call-arg]
    checks = config_checks(dev)
    assert by_name(checks, "secrets")[0].status == "warn"
    assert by_name(checks, "email")[0].status == "ok"
    assert by_name(checks, "llm")[0].status == "warn"


def test_report_lists_fixes_and_totals() -> None:
    text = format_report(
        [
            Check("database", "ok", "Connected to jobpilot"),
            Check("llm", "fail", "VOYAGE_API_KEY is not set", "Add VOYAGE_API_KEY"),
            Check("sources", "warn", "adzuna keys missing", "Get keys"),
        ]
    )
    lines = text.splitlines()
    assert lines[0].startswith("[OK  ] database")
    assert lines[1].startswith("[FAIL] llm") and "fix: Add VOYAGE_API_KEY" in lines[2]
    assert lines[-1] == "1 problem(s), 1 warning(s)."
    assert format_report([Check("database", "ok", "x")]).endswith("All good.")
