"""`python -m app.cli doctor`: is this environment ready to run JobPilot? (S65)

Config checks are pure (no I/O) so they are unit tested; live checks talk to MongoDB
and the mail server. Every problem comes with the fix.
"""

import asyncio
from dataclasses import dataclass
from typing import Any, Literal

import typer
from cryptography.fernet import Fernet

from app.config import Settings, get_settings
from app.db.client import Db, create_client, database
from app.db.indexes import JOBS_VECTOR_INDEX

Status = Literal["ok", "warn", "fail"]
ICON: dict[Status, str] = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    detail: str
    fix: str = ""


def _secret(value: Any) -> str:
    return value.get_secret_value() if value is not None else ""


def config_checks(s: Settings) -> list[Check]:
    prod = s.env == "production"
    out: list[Check] = []

    # LLMs and embeddings
    if s.fake_llm:
        out.append(
            Check(
                "llm",
                "warn",
                "FAKE_LLM is on: matching and tailoring use fake models",
                "Set FAKE_LLM=0 and add real API keys to use the agent for real",
            )
        )
    else:
        for name, value in (
            ("ANTHROPIC_API_KEY", s.anthropic_api_key),
            ("VOYAGE_API_KEY", s.voyage_api_key),
        ):
            if not _secret(value):
                out.append(
                    Check(
                        "llm",
                        "fail",
                        f"{name} is not set",
                        f"Add {name} to backend/.env (or the host's secret store)",
                    )
                )
        if _secret(s.anthropic_api_key) and _secret(s.voyage_api_key):
            out.append(Check("llm", "ok", "Anthropic and Voyage keys are set"))

    # Auth and secrets
    dev_secrets = [
        n
        for n in ("SESSION_SECRET", "SIGNING_SECRET", "OTP_SECRET")
        if _secret(getattr(s, n.lower())).endswith("change-me")
    ]
    if dev_secrets:
        out.append(
            Check(
                "secrets",
                "fail" if prod else "warn",
                f"Using the development value for {', '.join(dev_secrets)}",
                "Generate each with `openssl rand -hex 32`",
            )
        )
    else:
        out.append(Check("secrets", "ok", "Session, signing and OTP secrets are set"))
    if not s.allowed_emails:
        out.append(
            Check(
                "sign-in",
                "fail",
                "ALLOWED_EMAILS is empty: nobody can sign in",
                "Set ALLOWED_EMAILS=you@example.com",
            )
        )
    else:
        out.append(Check("sign-in", "ok", f"{len(s.allowed_emails)} allowed email(s)"))

    key = _secret(s.file_encryption_key)
    if not key:
        out.append(
            Check(
                "uploads",
                "fail",
                "FILE_ENCRYPTION_KEY is not set",
                'Generate one: python -c "from cryptography.fernet import Fernet; '
                'print(Fernet.generate_key().decode())"',
            )
        )
    else:
        try:
            Fernet(key.encode())
            out.append(Check("uploads", "ok", "Upload encryption key is valid"))
        except ValueError:
            out.append(
                Check(
                    "uploads",
                    "fail",
                    "FILE_ENCRYPTION_KEY is not a valid Fernet key",
                    "It must be 32 url-safe base64 bytes; generate a new one",
                )
            )

    if prod and not s.app_base_url.startswith("https://"):
        out.append(
            Check(
                "app url",
                "fail",
                f"APP_BASE_URL is {s.app_base_url}",
                "Use the public https:// URL (cookies and email links depend on it)",
            )
        )
    else:
        out.append(Check("app url", "ok", s.app_base_url))

    # Email
    if s.email_provider == "resend":
        if not _secret(s.resend_api_key):
            out.append(
                Check(
                    "email",
                    "fail",
                    "EMAIL_PROVIDER=resend but RESEND_API_KEY is empty",
                    "Add RESEND_API_KEY",
                )
            )
        elif s.email_from.rstrip(">").endswith(".local"):
            out.append(
                Check(
                    "email",
                    "fail",
                    f"EMAIL_FROM is {s.email_from}",
                    "Use an address on your Resend-verified domain (docs/email-deliverability.md)",
                )
            )
        else:
            out.append(Check("email", "ok", f"Resend, from {s.email_from}"))
    elif s.email_provider == "mailpit":
        out.append(
            Check(
                "email",
                "fail" if prod else "ok",
                f"Mailpit at {s.smtp_host}:{s.smtp_port} (local only)",
                "Set EMAIL_PROVIDER=resend for real email" if prod else "",
            )
        )
    else:
        out.append(
            Check(
                "email",
                "warn",
                "EMAIL_PROVIDER=fake: nothing is sent",
                "Use mailpit locally or resend in production",
            )
        )

    # Job sources
    if "adzuna" in s.job_sources and not (s.adzuna_app_id and _secret(s.adzuna_app_key)):
        out.append(
            Check(
                "sources",
                "warn",
                "adzuna is enabled but ADZUNA_APP_ID/KEY are missing",
                "Get free keys at developer.adzuna.com, or drop adzuna from JOB_SOURCES",
            )
        )
    else:
        out.append(Check("sources", "ok", f"Sources: {', '.join(s.job_sources) or 'none'}"))

    if s.langsmith_tracing and not _secret(s.langsmith_api_key):
        out.append(
            Check(
                "tracing",
                "warn",
                "LANGSMITH_TRACING=true but no LANGSMITH_API_KEY",
                "Add the key, or set LANGSMITH_TRACING=false",
            )
        )
    return out


async def live_checks(db: Db, s: Settings) -> list[Check]:
    out: list[Check] = []
    try:
        await db.command("ping")
        out.append(Check("database", "ok", f"Connected to {s.mongodb_db}"))
    except Exception as exc:
        return [
            Check(
                "database",
                "fail",
                f"Can't reach MongoDB: {str(exc)[:120]}",
                "Check MONGODB_URI; locally run `make up`",
            )
        ]

    try:
        found = {ix["name"]: ix async for ix in await db["jobs"].list_search_indexes()}
        ix = found.get(JOBS_VECTOR_INDEX)
        if ix is None:
            out.append(
                Check(
                    "vector index",
                    "fail",
                    f"{JOBS_VECTOR_INDEX} is missing",
                    "Run `python -m app.cli db-init`",
                )
            )
        elif ix.get("status", "READY") != "READY" and not ix.get("queryable", False):
            out.append(
                Check(
                    "vector index",
                    "warn",
                    f"{JOBS_VECTOR_INDEX} is {ix.get('status')}",
                    "Wait a minute for Atlas to build it",
                )
            )
        else:
            out.append(Check("vector index", "ok", f"{JOBS_VECTOR_INDEX} is ready"))
    except Exception as exc:
        out.append(
            Check(
                "vector index",
                "fail",
                f"Search indexes unavailable: {str(exc)[:120]}",
                "Vector search needs MongoDB Atlas or Atlas Local (docker compose)",
            )
        )

    boards = await db["company_boards"].count_documents({"enabled": True})
    if boards == 0 and any(p in s.job_sources for p in ("greenhouse", "lever", "ashby")):
        out.append(
            Check(
                "boards",
                "warn",
                "No company ATS boards to poll",
                "Run `python -m app.cli boards import`, then `boards check`",
            )
        )
    else:
        out.append(Check("boards", "ok", f"{boards} company board(s) enabled"))

    if s.email_provider == "mailpit":
        try:
            async with asyncio.timeout(3):
                _, writer = await asyncio.open_connection(s.smtp_host, s.smtp_port)
                writer.close()
            out.append(Check("smtp", "ok", f"Mailpit answers on {s.smtp_host}:{s.smtp_port}"))
        except (OSError, TimeoutError):
            out.append(
                Check(
                    "smtp",
                    "fail",
                    f"Nothing listening on {s.smtp_host}:{s.smtp_port}",
                    "Run `make up` to start Mailpit",
                )
            )
    return out


def format_report(checks: list[Check]) -> str:
    lines = []
    for c in checks:
        lines.append(f"[{ICON[c.status]}] {c.name:<13} {c.detail}")
        if c.fix and c.status != "ok":
            lines.append(f"       {'':<13} fix: {c.fix}")
    fails = sum(c.status == "fail" for c in checks)
    warns = sum(c.status == "warn" for c in checks)
    lines.append("")
    lines.append(
        "All good." if not fails and not warns else f"{fails} problem(s), {warns} warning(s)."
    )
    return "\n".join(lines)


def doctor() -> None:
    """Check settings, database, vector index, email and job sources, and print fixes."""
    settings = get_settings()

    async def go() -> list[Check]:
        client = create_client(settings)
        try:
            return await live_checks(database(client, settings.mongodb_db), settings)
        finally:
            await client.close()

    checks = config_checks(settings) + asyncio.run(go())
    typer.echo(format_report(checks))
    if any(c.status == "fail" for c in checks):
        raise typer.Exit(1)
