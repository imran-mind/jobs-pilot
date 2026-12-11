from typing import Any

import pytest
from langchain_core.messages import BaseMessage

from app.agents.deps import Deps
from app.agents.matching import nodes
from app.agents.matching.schemas import AssessedRequirement, Assessment
from app.core.clock import FixedClock
from app.email.base import FakeEmailSender
from app.llm.fakes import clear_fixtures, register_fixture
from tests.conftest import FIXED_NOW, make_settings
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit

DET: list[dict[str, Any]] = [
    {
        "text": "Java",
        "kind": "must",
        "canonical": "java",
        "status": "met",
        "evidence_ids": ["skill_java"],
    },
    {
        "text": "Ledger",
        "kind": "must",
        "canonical": "ledger",
        "status": "partial",
        "evidence_ids": ["exp_1_b1"],
    },
    {"text": "Rust", "kind": "nice", "canonical": "rust", "status": "missing", "evidence_ids": []},
]
VALID = {"skill_java", "exp_1", "exp_1_b1", "exp_2_b1"}


@pytest.fixture(autouse=True)
def _clean() -> None:
    clear_fixtures()


def test_invalid_evidence_dropped_and_only_partial_upgrades() -> None:
    raw = Assessment(
        requirements=[
            AssessedRequirement(text="ledger", status="met", evidence_ids=["exp_2_b1", "made_up"]),
            AssessedRequirement(text="Rust", status="met", evidence_ids=["made_up"]),
            AssessedRequirement(text="Java", status="missing", evidence_ids=[]),
        ]
    )
    reqs, _, _, _ = nodes.clean_assessment(raw, DET, VALID)
    by = {r["text"]: r for r in reqs}
    assert by["Ledger"]["status"] == "met"
    assert by["Ledger"]["evidence_ids"] == ["exp_1_b1", "exp_2_b1"]
    assert by["Rust"]["status"] == "missing"  # missing → met not allowed
    assert by["Java"]["status"] == "met"  # the model can't downgrade a met requirement


def test_partial_needs_valid_evidence_to_upgrade() -> None:
    raw = Assessment(
        requirements=[AssessedRequirement(text="Ledger", status="met", evidence_ids=["nope"])]
    )
    reqs, _, _, _ = nodes.clean_assessment(raw, DET, VALID)
    assert reqs[1]["status"] == "partial"


@pytest.mark.parametrize(("adj", "expected"), [(25, 10), (-40, -15), (3, 3), (-15, -15)])
def test_adjustment_clamped(adj: int, expected: int) -> None:
    _, _, _, out = nodes.clean_assessment(Assessment(adjustment=adj), DET, VALID)
    assert out == expected


def test_copy_limits() -> None:
    raw = Assessment(why_fits=["a", "b", "c", "d", " "], gaps=["x" * 300, "y", "z"])
    _, why, gaps, _ = nodes.clean_assessment(raw, DET, VALID)
    assert why == ["a", "b", "c"]
    assert len(gaps) == 2 and len(gaps[0]) == nodes.MAX_LINE and gaps[0].endswith("…")


async def test_llm_assess_scrubs_pii_and_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    profile = await ravi_profile()
    profile.summary = "Reach me at ravi.menon@example.com or +91 98450 12345."
    calls: list[str] = []
    real = nodes.pii.scrub

    def spy(text: str) -> tuple[str, dict[str, str]]:
        calls.append(text)
        return real(text)

    monkeypatch.setattr(nodes.pii, "scrub", spy)
    seen: list[str] = []

    def capture(messages: list[BaseMessage]) -> dict[str, Any]:
        seen.append("\n".join(str(m.content) for m in messages))
        return {"requirements": [], "why_fits": [], "gaps": [], "adjustment": 0}

    register_fixture("matching.assess", capture)
    deps = Deps(
        db=None,  # type: ignore[arg-type]
        settings=make_settings(),
        clock=FixedClock(FIXED_NOW),
        email=FakeEmailSender(),
    )
    entry = {
        "job": {
            "id": "6b1c240eb685ae160c4d3074",
            "title": "Senior Backend Engineer",
            "company": "Northwind Pay",
            "company_normalized": "northwind pay",
            "source": "fixtures",
            "analysis": {"must_have_skills": [{"name": "Java", "canonical": "java"}]},
        },
        "requirements": DET,
    }
    state: Any = {"profile": profile.model_dump(mode="json", by_alias=True), "shortlist": [entry]}
    out = await nodes.llm_assess(state, {"metadata": {}}, deps)
    assert calls and "ravi.menon@example.com" in calls[0]
    assert seen and "ravi.menon@example.com" not in seen[0] and "98450" not in seen[0]
    got = out["shortlist"][0]
    assert got["why_fits"] == [
        "You have 1 of the must-haves: Java (up to 7 years)",
        "Related experience with Ledger",
    ]
    assert got["gaps"] == ["Nice to have: Rust"]
    assert got["adjustment"] == 0
