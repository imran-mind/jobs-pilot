"""Log redaction (S63): no email addresses or phone numbers in log events."""

import re
from collections.abc import MutableMapping
from typing import Any

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# 10-15 digits, optionally led by + and split by spaces, dots, dashes or brackets,
# not glued to other letters/digits (so ids, hashes and ISO dates are left alone).
PHONE_RE = re.compile(r"(?<![\w+])\+?\(?\d(?:[\s().-]{0,2}\d){9,14}(?![\w])")


DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _phone(match: re.Match[str]) -> str:
    # "2026-12-11 08:00" has ten digits too; dates are not phone numbers.
    return match.group(0) if DATE_RE.match(match.group(0)) else "[phone]"


def redact_text(text: str) -> str:
    text = EMAIL_RE.sub("[email]", text)
    return PHONE_RE.sub(_phone, text)


def redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {k: redact_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return type(value)(redact_value(v) for v in value)
    if isinstance(value, BaseException):
        return redact_text(f"{type(value).__name__}: {value}")
    return value


def redact_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """structlog processor: scrub every string in the event, including nested values."""
    for key, value in list(event_dict.items()):
        if key == "exc_info":
            continue
        event_dict[key] = redact_value(value)
    return event_dict
