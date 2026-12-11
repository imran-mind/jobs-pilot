import httpx
import pytest
import respx

from app.email.base import FakeEmailSender, ResendSender, get_email_sender
from app.rendering.email import render_email
from tests.conftest import make_settings

pytestmark = pytest.mark.unit


async def test_fake_sender_records_messages() -> None:
    sender = FakeEmailSender()
    mid = await sender.send("ravi.menon@example.com", "Hi", "<p>Hi</p>", "Hi", {"X-Test": "1"})
    assert mid.startswith("fake-")
    assert sender.sent[0].to == "ravi.menon@example.com"
    assert sender.sent[0].headers == {"X-Test": "1"}


def test_renderer_produces_html_with_inline_css_and_text() -> None:
    out = render_email("otp", "Your code", code="123456", ttl_minutes=10)
    assert "123456" in out.html and "123456" in out.text
    assert 'width="600"' in out.html
    assert "style=" in out.html  # CSS inlined
    assert "<" not in out.text


def test_provider_is_chosen_by_settings() -> None:
    assert isinstance(get_email_sender(make_settings(email_provider="fake")), FakeEmailSender)


@respx.mock
async def test_resend_sender_posts_to_api() -> None:
    route = respx.post("https://api.resend.com/emails").mock(
        return_value=httpx.Response(200, json={"id": "re_123"})
    )
    sender = ResendSender(make_settings(email_provider="resend", resend_api_key="k"))
    mid = await sender.send("ravi.menon@example.com", "S", "<p>h</p>", "t")
    assert mid == "re_123"
    assert route.calls[0].request.headers["Authorization"] == "Bearer k"
