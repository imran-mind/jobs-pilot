"""Prompt files: `prompts/<graph>/<node>.md` with a version header.

Header: `<!-- prompt: matching.assess v2 -->`. Optional `---user---` line separates the system
prompt (above) from the user message template (below). Rendering uses StrictUndefined, so a
missing variable is an error, not an empty string.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, StrictUndefined, UndefinedError

from app.core.errors import AppError

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
_HEADER = re.compile(r"^<!--\s*prompt:\s*([\w.]+)\s+v(\d+)\s*-->\s*$", re.MULTILINE)
_SPLIT = "---user---"
_env = Environment(undefined=StrictUndefined, keep_trailing_newline=False, autoescape=False)


class PromptError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__("prompt_error", message, 500)


@dataclass(frozen=True)
class RenderedPrompt:
    prompt_id: str
    version: int
    system: str
    user: str

    @property
    def tag(self) -> str:
        return f"{self.prompt_id} v{self.version}"


@dataclass(frozen=True)
class Prompt:
    prompt_id: str
    version: int
    system_template: str
    user_template: str

    def render(self, **variables: Any) -> RenderedPrompt:
        try:
            system = _env.from_string(self.system_template).render(**variables).strip()
            user = _env.from_string(self.user_template).render(**variables).strip()
        except UndefinedError as exc:
            raise PromptError(f"prompt {self.prompt_id}: {exc.message}") from exc
        return RenderedPrompt(self.prompt_id, self.version, system, user)


def parse_prompt(text: str, source: str = "<string>") -> Prompt:
    match = _HEADER.search(text)
    if not match:
        raise PromptError(f"{source}: missing '<!-- prompt: <id> v<N> -->' header")
    body = text[match.end() :]
    system, _, user = body.partition(_SPLIT)
    return Prompt(match.group(1), int(match.group(2)), system.strip(), user.strip())


@lru_cache(maxsize=128)
def load_prompt(name: str, base_dir: Path = PROMPTS_DIR) -> Prompt:
    """`name` is `<graph>/<node>`, e.g. `matching/assess`."""
    path = base_dir / f"{name}.md"
    if not path.is_file():
        raise PromptError(f"prompt file not found: {name}")
    return parse_prompt(path.read_text(encoding="utf-8"), str(path))
