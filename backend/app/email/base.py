"""EmailSender interface and implementations (Mailpit for dev/test, Resend for production)."""

import asyncio
import smtplib
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from typing import Protocol

import httpx
import structlog

from app.config import Settings
from app.core.errors import AppError

log = structlog.get_logger(__name__)


class EmailSendError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("email_send_failed", message, 502)


class EmailSender(Protocol):
    async def send(
        self,
        to: str,
        subject: str,
        html: str,
        text: str,
        headers: dict[str, str] | None = None,
    ) -> str: ...


@dataclass
class SentEmail:
    to: str
    subject: str
    html: str
    text: str
    headers: dict[str, str]
    message_id: str


@dataclass
class FakeEmailSender:
    """In-memory sender for unit tests."""

    sent: list[SentEmail] = field(default_factory=list)

    async def send(
        self, to: str, subject: str, html: str, text: str, headers: dict[str, str] | None = None
    ) -> str:
        message_id = f"fake-{uuid.uuid4().hex}"
        self.sent.append(SentEmail(to, subject, html, text, dict(headers or {}), message_id))
        return message_id


class MailpitSender:
    """Plain SMTP (Mailpit locally on :1025)."""

    def __init__(self, settings: Settings) -> None:
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.sender = settings.email_from

    def _build(
        self, to: str, subject: str, html: str, text: str, headers: dict[str, str] | None
    ) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        domain = parseaddr(self.sender)[1].split("@")[-1] or "jobpilot.local"
        msg["Message-ID"] = make_msgid(domain=domain)
        for key, value in (headers or {}).items():
            msg[key] = value
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        return msg

    def _send_sync(self, msg: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.send_message(msg)

    async def send(
        self, to: str, subject: str, html: str, text: str, headers: dict[str, str] | None = None
    ) -> str:
        msg = self._build(to, subject, html, text, headers)
        try:
            await asyncio.to_thread(self._send_sync, msg)
        except (OSError, smtplib.SMTPException) as exc:
            log.error("email.smtp_failed", error=str(exc))
            raise EmailSendError("Could not send email") from exc
        return str(msg["Message-ID"])


class ResendSender:
    """Resend HTTP API (production)."""

    url = "https://api.resend.com/emails"

    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        if settings.resend_api_key is None:
            raise ValueError("RESEND_API_KEY is required when EMAIL_PROVIDER=resend")
        self.api_key = settings.resend_api_key.get_secret_value()
        self.sender = settings.email_from
        self.client = client or httpx.AsyncClient(timeout=15)

    async def send(
        self, to: str, subject: str, html: str, text: str, headers: dict[str, str] | None = None
    ) -> str:
        payload: dict[str, object] = {
            "from": self.sender,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        }
        if headers:
            payload["headers"] = headers
        try:
            r = await self.client.post(
                self.url, json=payload, headers={"Authorization": f"Bearer {self.api_key}"}
            )
        except httpx.HTTPError as exc:
            raise EmailSendError("Could not reach the email provider") from exc
        if r.status_code >= 400:
            log.error("email.resend_failed", status=r.status_code)
            raise EmailSendError("The email provider rejected the message")
        return str(r.json().get("id", ""))


def get_email_sender(settings: Settings) -> EmailSender:
    match settings.email_provider:
        case "resend":
            return ResendSender(settings)
        case "fake":
            return FakeEmailSender()
        case _:
            return MailpitSender(settings)
