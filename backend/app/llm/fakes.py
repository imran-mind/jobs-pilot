"""Deterministic fakes used when FAKE_LLM=1 (tests, e2e, offline dev).

Chat: `FakeChatModel.with_structured_output(Schema)` returns, in order of preference:
  1. an object registered in-process with `register_fixture(prompt_id, obj)` (tests),
  2. `<fixtures>/<prompt_id>/<input_hash>.json`,
  3. a fixture whose `"_match"` text appears in the prompt,
  4. `<fixtures>/<prompt_id>/default.json`,
  5. a schema-valid object generated from the Pydantic model.
The prompt id comes from the call's `config["metadata"]["prompt_id"]`.

Embeddings: hashed bag-of-words, L2-normalised, so the same text gives the same vector and texts
sharing words are closer (enough for vector-search tests).
"""

import hashlib
import json
import math
import re
import types
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import BaseModel, ConfigDict

type FixtureValue = dict[str, Any] | BaseModel | Callable[[list[BaseMessage]], dict[str, Any]]

# prompt_id -> queue of one-shot responses (consumed in order), then sticky responses
_ONE_SHOT: dict[str, deque[FixtureValue]] = defaultdict(deque)
_STICKY: dict[str, FixtureValue] = {}


def register_fixture(prompt_id: str, value: FixtureValue, *, once: bool = False) -> None:
    """Make the fake return `value` for `prompt_id`. `once=True` queues a single response."""
    if once:
        _ONE_SHOT[prompt_id].append(value)
    else:
        _STICKY[prompt_id] = value


def clear_fixtures() -> None:
    _ONE_SHOT.clear()
    _STICKY.clear()


def input_hash(messages: Sequence[BaseMessage]) -> str:
    payload = json.dumps([[m.type, m.content] for m in messages], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _example_for(annotation: Any, name: str = "") -> Any:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if annotation is type(None):
        return None
    if origin in (Union, types.UnionType):
        non_none = [a for a in args if a is not type(None)]
        return None if len(non_none) < len(args) else _example_for(non_none[0], name)
    if origin is Literal:
        return args[0]
    if origin in (list, set, tuple, Sequence):
        return []
    if origin is dict:
        return {}
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return generate_example(annotation)
    if annotation is bool:
        return False
    if annotation is int:
        return 0
    if annotation is float:
        return 0.0
    if annotation is str:
        return f"example {name}".strip()
    return None


def generate_example(schema: type[BaseModel]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, field in schema.model_fields.items():
        if not field.is_required():
            continue
        out[name] = _example_for(field.annotation, name)
    return schema.model_validate(out).model_dump(mode="json")


def _match_fixture(folder: Path, messages: Sequence[BaseMessage]) -> dict[str, Any] | None:
    """Fixtures may declare `"_match": "text"` (or a list, all required) to be chosen when the
    prompt contains that text. Keeps fixtures readable and robust to prompt wording changes."""
    if not folder.is_dir():
        return None
    haystack = "\n".join(str(m.content) for m in messages)
    for path in sorted(folder.glob("*.json")):
        data: dict[str, Any] = json.loads(path.read_text())
        needles = data.get("_match")
        if needles is None:
            continue
        needles = [needles] if isinstance(needles, str) else needles
        if all(n in haystack for n in needles):
            return {k: v for k, v in data.items() if k != "_match"}
    return None


class FakeChatModel(BaseChatModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    fixtures_dir: str = "tests/fixtures/llm"
    schema_: type[BaseModel] | None = None
    model_name: str = "fake"

    @property
    def _llm_type(self) -> str:
        return "fake-structured"

    def _resolve(self, messages: list[BaseMessage], prompt_id: str) -> dict[str, Any]:
        value: FixtureValue | None = None
        if _ONE_SHOT.get(prompt_id):
            value = _ONE_SHOT[prompt_id].popleft()
        elif prompt_id in _STICKY:
            value = _STICKY[prompt_id]
        if value is not None:
            if callable(value) and not isinstance(value, BaseModel):
                return value(messages)
            return value.model_dump(mode="json") if isinstance(value, BaseModel) else value
        folder = Path(self.fixtures_dir) / prompt_id
        exact = folder / f"{input_hash(messages)}.json"
        if exact.is_file():
            loaded: dict[str, Any] = json.loads(exact.read_text())
            return loaded
        matched = _match_fixture(folder, messages)
        if matched is not None:
            return matched
        default = folder / "default.json"
        if default.is_file():
            loaded = json.loads(default.read_text())
            return loaded
        if self.schema_ is None:
            return {"text": "ok"}
        return generate_example(self.schema_)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        metadata = (run_manager.metadata if run_manager else {}) or {}
        prompt_id = str(metadata.get("prompt_id", "default"))
        data = self._resolve(messages, prompt_id)
        content = json.dumps(data)
        in_tokens = sum(len(str(m.content)) for m in messages) // 4
        message = AIMessage(
            content=content,
            usage_metadata={
                "input_tokens": in_tokens,
                "output_tokens": len(content) // 4,
                "total_tokens": in_tokens + len(content) // 4,
            },
            response_metadata={"model_name": self.model_name},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    def with_structured_output(  # type: ignore[override]
        self, schema: type[BaseModel], *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[Any, Any]:
        bound = self.model_copy(update={"schema_": schema})

        def parse(message: BaseMessage) -> BaseModel:
            return schema.model_validate_json(str(message.content))

        return bound | RunnableLambda(parse)


_TOKEN = re.compile(r"[a-z0-9+#.]+")


class FakeEmbeddings(Embeddings):
    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        tokens = _TOKEN.findall(text.lower()) or ["<empty>"]
        for tok in tokens:
            h = hashlib.sha256(tok.encode()).digest()
            idx = int.from_bytes(h[:4], "big") % self.dimensions
            vec[idx] += 1.0 if h[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embed_documents(texts)

    async def aembed_query(self, text: str) -> list[float]:
        return self.embed_query(text)
