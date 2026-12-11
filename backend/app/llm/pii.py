"""Strip PII (emails, phone numbers, URLs, street addresses) before text goes to a prompt.

`scrub` returns the scrubbed text and a mapping so `restore` can put values back when the final
resume is rendered (CLAUDE.md rule 6).
"""

import re

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_URL = re.compile(
    r"\bhttps?://[^\s<>()\"']+|\bwww\.[^\s<>()\"']+|"
    r"\b(?:linkedin\.com|github\.com|gitlab\.com|twitter\.com|x\.com)/[^\s<>()\"']+",
    re.IGNORECASE,
)
# Phone: optional +country code, then digits with spaces, dots, dashes or brackets; >= 10 digits.
_PHONE_CANDIDATE = re.compile(
    r"(?<![\w.])(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?){2,5}\d{2,5}(?![\w%])"
)
_STREET_WORDS = (
    r"street|st\.?|road|rd\.?|avenue|ave\.?|lane|ln\.?|boulevard|blvd\.?|drive|dr\.?|"
    r"nagar|layout|cross|main road|sector|block|apartment|apt\.?|flat|floor|strasse|straße|"
    r"rue|via|calle|marg|colony"
)
_ADDRESS = re.compile(
    r"^[ \t]*(?:(?:flat|apt\.?|apartment|house|no\.?|#)\s*)?\d+[\w/-]*,?\s+"
    rf"[^\n]{{0,80}}?\b(?:{_STREET_WORDS})\b[^\n]*$",
    re.IGNORECASE | re.MULTILINE,
)

_PLACEHOLDER = re.compile(r"\[(EMAIL|PHONE|URL|ADDRESS)_(\d+)\]")


def _digits(s: str) -> int:
    return sum(ch.isdigit() for ch in s)


def scrub(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    counters: dict[str, int] = {}

    def make(kind: str, value: str) -> str:
        for placeholder, existing in mapping.items():
            if existing == value and placeholder.startswith(f"[{kind}_"):
                return placeholder
        counters[kind] = counters.get(kind, 0) + 1
        placeholder = f"[{kind}_{counters[kind]}]"
        mapping[placeholder] = value
        return placeholder

    text = _EMAIL.sub(lambda m: make("EMAIL", m.group(0)), text)
    text = _URL.sub(lambda m: make("URL", m.group(0).rstrip(".,;")) + _trailing(m.group(0)), text)
    text = _ADDRESS.sub(lambda m: make("ADDRESS", m.group(0).strip()), text)

    def phone(m: re.Match[str]) -> str:
        value = m.group(0)
        if _digits(value) < 10 or _digits(value) > 15:
            return value
        stripped = value.strip()
        if re.fullmatch(r"\d{4}\s*[-–]\s*\d{4}", stripped):  # year ranges
            return value
        lead = value[: len(value) - len(value.lstrip())]
        return lead + make("PHONE", stripped)

    text = _PHONE_CANDIDATE.sub(phone, text)
    return text, mapping


def _trailing(raw: str) -> str:
    stripped = raw.rstrip(".,;")
    return raw[len(stripped) :]


def restore(text: str, mapping: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
