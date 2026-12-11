"""Splits LinkedIn "Save to PDF" text into its known sections."""

import re

SECTIONS = [
    "Contact",
    "Top Skills",
    "Languages",
    "Certifications",
    "Honors-Awards",
    "Publications",
    "Summary",
    "Experience",
    "Education",
]
_HEADING = re.compile(rf"^({'|'.join(re.escape(s) for s in SECTIONS)})$")


def split_sections(text: str) -> dict[str, str]:
    """Returns {section: text}. Text before the first heading goes under "Header"."""
    sections: dict[str, list[str]] = {"Header": []}
    current = "Header"
    for line in text.split("\n"):
        stripped = line.strip()
        if _HEADING.match(stripped):
            current = stripped
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def looks_like_linkedin_export(text: str) -> bool:
    found = {s for s in split_sections(text) if s != "Header"}
    return {"Experience"} <= found and len(found & {"Contact", "Top Skills"}) >= 1
