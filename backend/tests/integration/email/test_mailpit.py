import uuid

import pytest

from app.email.base import MailpitSender
from app.rendering.email import render_email
from tests.conftest import make_settings
from tests.integration.mailpit import messages_to

pytestmark = pytest.mark.integration


async def test_mailpit_sender_delivers_visible_message() -> None:
    to = f"ravi.{uuid.uuid4().hex[:8]}@example.com"
    out = render_email("otp", "Your JobPilot code", code="654321", ttl_minutes=10)
    await MailpitSender(make_settings(email_provider="mailpit")).send(
        to, out.subject, out.html, out.text
    )
    msgs = await messages_to(to)
    assert len(msgs) == 1
    assert msgs[0]["Subject"] == "Your JobPilot code"
