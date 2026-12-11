from typing import Any

import pytest

from app.agents.deps import Deps
from app.agents.profile_ingestion import nodes
from app.core.clock import FixedClock
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures, register_fixture
from app.llm.structured import LlmOutputError
from tests.conftest import FIXED_NOW, make_settings

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


def deps() -> Deps:
    return Deps(
        db=None, settings=make_settings(), clock=FixedClock(FIXED_NOW), email=FakeEmailSender()
    )  # type: ignore[arg-type]


CONFIG: Any = {"metadata": {"user_id": "u", "run_id": "r", "graph": "profile_ingestion"}}


async def test_extract_structured_returns_parsed_document_with_clean_dates() -> None:
    register_fixture(
        "profile_ingestion.extract",
        {
            "experiences": [
                {
                    "company": " Flipkart ",
                    "title": "SDE III",
                    "start": "2022",
                    "end": None,
                    "bullets": ["  Built   things  ", ""],
                }
            ]
        },
    )
    out = await nodes.extract_structured_resume(
        {"resume_text": "SDE III — Flipkart"}, CONFIG, deps()
    )
    exp = out["resume_parsed"]["experiences"][0]
    assert exp["company"] == "Flipkart"
    assert exp["start"] == "2022-01"
    assert exp["bullets"] == ["Built things"]


async def test_resume_fixture_is_used_for_ravi_text() -> None:
    out = await nodes.extract_structured_resume(
        {"resume_text": "Ravi Menon\nSDE III — Flipkart, Bangalore"}, CONFIG, deps()
    )
    assert out["resume_parsed"]["experiences"][0]["title"] == "SDE III"


async def test_invalid_output_retried_once_then_fails() -> None:
    register_fixture("profile_ingestion.extract", {"experiences": [{"company": 1}]}, once=True)
    register_fixture("profile_ingestion.extract", {"experiences": [{"company": 2}]}, once=True)
    with pytest.raises(LlmOutputError):
        await nodes.extract_structured_resume({"resume_text": "x"}, CONFIG, deps())


async def test_linkedin_node_skips_when_missing() -> None:
    assert await nodes.extract_structured_linkedin({"linkedin_text": None}, CONFIG, deps()) == {
        "linkedin_parsed": None
    }


def test_routing_on_conflicts() -> None:
    assert nodes.has_conflicts({"draft": {"conflicts": [{"id": "c_1"}]}}) == "await_user"
    assert nodes.has_conflicts({"draft": {"conflicts": []}}) == "embed_profile"
