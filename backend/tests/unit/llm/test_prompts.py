import pytest

from app.llm.prompts import PromptError, load_prompt, parse_prompt

pytestmark = pytest.mark.unit


def test_loads_prompt_file_with_version() -> None:
    p = load_prompt("_test/echo")
    assert p.prompt_id == "_test.echo" and p.version == 1
    r = p.render(who="Ravi", what="hello")
    assert r.system == "You are a test prompt for Ravi."
    assert r.user == "Say hello."
    assert r.tag == "_test.echo v1"


def test_missing_variable_is_an_error() -> None:
    with pytest.raises(PromptError, match="what"):
        load_prompt("_test/echo").render(who="Ravi")


def test_missing_header_is_an_error() -> None:
    with pytest.raises(PromptError):
        parse_prompt("no header")


def test_missing_file_is_an_error() -> None:
    with pytest.raises(PromptError):
        load_prompt("nope/nothing")
