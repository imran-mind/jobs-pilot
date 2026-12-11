import json
from pathlib import Path
from typing import Any

import pytest

from app.agents.deps import Deps
from app.agents.tailoring import nodes
from app.agents.tailoring.state import TailoringState
from app.core.clock import FixedClock
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures, register_fixture
from tests.conftest import FIXED_NOW, make_settings
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit

FAITHFUL = json.loads(Path("tests/fixtures/llm/tailoring.rewrite/default.json").read_text())
CONFIG: Any = {"metadata": {"graph": "tailoring"}}


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


@pytest.fixture
def deps() -> Deps:
    return Deps(
        db=None,  # type: ignore[arg-type]
        settings=make_settings(),
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
    )


async def state(**extra: Any) -> TailoringState:
    profile = await ravi_profile()
    base: TailoringState = {
        "user_id": str(profile.user_id),
        "match_id": "0" * 24,
        "profile": profile.model_dump(mode="json", exclude={"embedding"}),
        "profile_version": 1,
        "job": {"title": "Senior Backend Engineer", "company": "Northwind Pay", "analysis": {}},
        "attempts": 1,
        "issues": [],
    }
    base.update(extra)  # type: ignore[typeddict-item]
    return base


async def test_faithful_draft_passes_code_and_judge(deps: Deps) -> None:
    out = await nodes.verify_grounding(await state(draft=FAITHFUL), CONFIG, deps)
    assert out["passed"] is True and out["issues"] == []
    assert out["tailored"]["experiences"][0]["title"] == "SDE III"


async def test_judge_flags_unsupported_claim(deps: Deps) -> None:
    register_fixture(
        "tailoring.judge",
        {"unsupported": [{"line": "exp_1 bullet 2", "claim": "Led", "reason": "was a member"}]},
    )
    out = await nodes.verify_grounding(await state(draft=FAITHFUL), CONFIG, deps)
    assert out["passed"] is False and out["tailored"] is None
    assert out["issues"] == ["exp_1 bullet 2: unsupported claim “Led”: was a member"]


async def test_code_failure_skips_judge_and_feeds_issues_back(deps: Deps) -> None:
    calls: list[int] = []

    def judge(_: Any) -> dict[str, Any]:
        calls.append(1)
        return {"unsupported": []}

    register_fixture("tailoring.judge", judge)
    bad = json.loads(json.dumps(FAITHFUL))
    bad["experiences"][0]["bullets"][0]["text"] = bad["experiences"][0]["bullets"][0][
        "text"
    ].replace("38%", "45%")
    out = await nodes.verify_grounding(await state(draft=bad), CONFIG, deps)
    assert out["passed"] is False and not calls
    assert any("45" in i for i in out["issues"])


async def test_rewrite_prompt_carries_previous_issues(deps: Deps) -> None:
    seen: list[str] = []

    def rewrite(messages: Any) -> dict[str, Any]:
        seen.append(str(messages[-1].content))
        return FAITHFUL

    register_fixture("tailoring.rewrite", rewrite)
    s = await state(attempts=1, issues=["exp_1 bullet 1: Numbers 45 do not appear"])
    out = await nodes.rewrite(s, CONFIG, deps)
    assert out["attempts"] == 2 and out["draft"] is not None
    assert "Numbers 45 do not appear" in seen[0]
    assert "ravi.menon@example.com" not in seen[0] and "98450" not in seen[0]  # no contact PII


async def test_route_after_verify(deps: Deps) -> None:
    assert nodes.route_after_verify(await state(passed=True), deps) == "render_files"
    assert nodes.route_after_verify(await state(passed=False, attempts=1), deps) == "rewrite"
    assert (
        nodes.route_after_verify(await state(passed=False, attempts=2), deps)
        == "fallback_untailored"
    )


async def test_fallback_is_the_original_resume(deps: Deps) -> None:
    out = nodes.fallback_untailored(await state(evidence=[]))
    assert out["status"] == "fallback"
    first = out["tailored"]["experiences"][0]["bullets"][0]
    assert first["text"].startswith("Built idempotent payment-status consumers on Kafka")
