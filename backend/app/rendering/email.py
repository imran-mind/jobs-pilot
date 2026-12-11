"""Render email templates to HTML (inlined CSS) and plain text."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from premailer import Premailer

TEMPLATES = Path(__file__).parent / "templates" / "email"

_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


def render_email(name: str, subject: str, **context: Any) -> RenderedEmail:
    """Renders `<name>.html` and `<name>.txt`. HTML CSS is inlined for email clients."""
    html = _env.get_template(f"{name}.html").render(subject=subject, **context)
    html = Premailer(
        html,
        keep_style_tags=True,
        remove_classes=False,
        disable_validation=True,
        cssutils_logging_level="CRITICAL",
    ).transform()
    text = _env.get_template(f"{name}.txt").render(subject=subject, **context)
    return RenderedEmail(subject=subject, html=html, text=text.strip() + "\n")
