import json
from pathlib import Path

import pytest
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from app.llm.fakes import (
    FakeChatModel,
    FakeEmbeddings,
    clear_fixtures,
    input_hash,
    register_fixture,
)
from app.llm.prompts import parse_prompt
from app.llm.structured import call_structured

pytestmark = pytest.mark.unit


class Answer(BaseModel):
    text: str
    score: int
    tags: list[str] = []


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


def _prompt(what: str = "hi"):  # type: ignore[no-untyped-def]
    return parse_prompt("<!-- prompt: t.answer v1 -->\nsys\n---user---\n{{ what }}").render(
        what=what
    )


async def test_fake_returns_fixture_for_matching_input_hash_and_default_otherwise(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "t.answer"
    folder.mkdir()
    prompt = _prompt("hello")
    from app.llm.structured import to_messages

    h = input_hash(to_messages(prompt))
    (folder / f"{h}.json").write_text(json.dumps({"text": "exact", "score": 9}))
    (folder / "default.json").write_text(json.dumps({"text": "default", "score": 1}))
    model = FakeChatModel(fixtures_dir=str(tmp_path))

    exact = await call_structured(model, Answer, prompt)
    other = await call_structured(model, Answer, _prompt("something else"))
    assert exact == Answer(text="exact", score=9)
    assert other == Answer(text="default", score=1)


async def test_fake_generates_schema_valid_object_without_fixtures(tmp_path: Path) -> None:
    out = await call_structured(FakeChatModel(fixtures_dir=str(tmp_path)), Answer, _prompt())
    assert isinstance(out, Answer)
    assert out.score == 0


async def test_registered_fixture_wins_and_once_is_consumed(tmp_path: Path) -> None:
    model = FakeChatModel(fixtures_dir=str(tmp_path))
    register_fixture("t.answer", {"text": "sticky", "score": 2})
    register_fixture("t.answer", Answer(text="first", score=1), once=True)
    assert (await call_structured(model, Answer, _prompt())).text == "first"
    assert (await call_structured(model, Answer, _prompt())).text == "sticky"


async def test_invalid_output_retries_then_fails(tmp_path: Path) -> None:
    from app.llm.structured import LlmOutputError

    register_fixture("t.answer", {"text": "no score"})
    with pytest.raises(LlmOutputError):
        await call_structured(FakeChatModel(fixtures_dir=str(tmp_path)), Answer, _prompt())


async def test_invalid_then_valid_succeeds_on_retry(tmp_path: Path) -> None:
    register_fixture("t.answer", {"bad": True}, once=True)
    register_fixture("t.answer", {"text": "ok", "score": 3})
    out = await call_structured(FakeChatModel(fixtures_dir=str(tmp_path)), Answer, _prompt())
    assert out.score == 3


def test_fake_embeddings_are_deterministic_with_right_dimension() -> None:
    emb = FakeEmbeddings(64)
    a = emb.embed_query("Senior backend engineer Python Kafka")
    b = emb.embed_query("Senior backend engineer Python Kafka")
    c = emb.embed_query("Pastry chef")
    assert a == b and len(a) == 64
    near = sum(x * y for x, y in zip(a, emb.embed_query("backend engineer Python"), strict=True))
    far = sum(x * y for x, y in zip(a, c, strict=True))
    assert near > far


async def test_plain_invoke_returns_message() -> None:
    msg = await FakeChatModel().ainvoke([HumanMessage("hi")])
    assert msg.content
