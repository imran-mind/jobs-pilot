"""Text normalisation shared by the PDF and DOCX extractors."""

import re
import unicodedata

BULLETS = "•▪◦●○■-–*"
_BULLET_LINE = re.compile(rf"^\s*[{re.escape(BULLETS)}]\s*")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for raw in text.split("\n"):
        line = re.sub(r"[ \t ]+", " ", raw).strip()
        if _BULLET_LINE.match(line):
            line = "• " + _BULLET_LINE.sub("", line)
        lines.append(line)
    out = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", out).strip()
