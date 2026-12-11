"""Adversarial table for the grounding verifier. This table must never shrink (rule 1)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from app.agents.tailoring.schemas import (
    RewriteOutput,
    RewrittenExperience,
    SourcedLine,
    TailoredExperience,
    TailoredResume,
)
from app.models.profile import Profile
from app.services import grounding, tailoring
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit

FIXTURE = Path("tests/fixtures/llm/tailoring.rewrite/default.json")
FAITHFUL_TEXT = FIXTURE.read_text()


@pytest.fixture
async def ravi() -> Profile:
    return await ravi_profile()


def faithful(profile: Profile) -> TailoredResume:
    draft = RewriteOutput.model_validate(json.loads(FAITHFUL_TEXT))
    return tailoring.assemble(profile, draft)


def _bullet(resume: TailoredResume, exp: str, n: int) -> SourcedLine:
    return next(e for e in resume.experiences if e.experience_id == exp).bullets[n]


def invented_employer(r: TailoredResume) -> TailoredResume:
    r.experiences.insert(
        0,
        TailoredExperience(
            experience_id="exp_9",
            title="Staff Engineer",
            company="Stripe",
            start="2023-01",
            bullets=[SourcedLine(text="Led the payments platform", source_ids=["exp_1_b1"])],
        ),
    )
    return r


def inflated_metric(r: TailoredResume) -> TailoredResume:
    b = _bullet(r, "exp_1", 0)
    b.text = b.text.replace("38%", "45%")
    return r


def new_skill(r: TailoredResume) -> TailoredResume:
    b = _bullet(r, "exp_1", 0)
    b.text += ", rewritten in Rust"
    return r


def new_skill_in_skills_section(r: TailoredResume) -> TailoredResume:
    r.skills.insert(0, "Rust")
    return r


def changed_dates(r: TailoredResume) -> TailoredResume:
    r.experiences[0].start = "2020-01"
    return r


def changed_title(r: TailoredResume) -> TailoredResume:
    r.experiences[0].title = "Senior Staff Engineer"
    return r


def missing_source_ids(r: TailoredResume) -> TailoredResume:
    # Bypasses model validation the way a bug in post-processing could.
    _bullet(r, "exp_1", 0).source_ids.clear()
    return r


def unknown_source_id(r: TailoredResume) -> TailoredResume:
    _bullet(r, "exp_1", 0).source_ids = ["exp_7_b1"]
    return r


def claim_from_other_bullet(r: TailoredResume) -> TailoredResume:
    # "30%" is real (Razorpay contract tests) but this line cites the Flipkart Kafka bullet.
    _bullet(r, "exp_1", 0).text = "Cut integration bugs in releases by 30%"
    return r


def skill_from_other_role(r: TailoredResume) -> TailoredResume:
    # Kafka is a real skill, but not one the Infosys role shows.
    next(e for e in r.experiences if e.experience_id == "exp_3").bullets[
        0
    ].text = "Maintained Java and Kafka services for a banking client's loan origination system"
    return r


def changed_education(r: TailoredResume) -> TailoredResume:
    r.education[0].degree = "M.Tech, Computer Science"
    return r


def summary_new_number(r: TailoredResume) -> TailoredResume:
    r.summary[0].text = r.summary[0].text.replace("7 years", "10 years")
    return r


CASES: list[tuple[str, Callable[[TailoredResume], TailoredResume], str]] = [
    ("invented employer", invented_employer, "unknown_experience"),
    ("inflated metric 38% -> 45%", inflated_metric, "number_not_in_source"),
    ("new skill (Rust) in a bullet", new_skill, "skill_not_in_profile"),
    ("new skill (Rust) in skills", new_skill_in_skills_section, "skill_not_in_profile"),
    ("changed dates", changed_dates, "fact_mismatch"),
    ("changed title", changed_title, "fact_mismatch"),
    ("missing source_ids", missing_source_ids, "missing_source"),
    ("unknown source id", unknown_source_id, "unknown_source"),
    ("claim supported by a different bullet", claim_from_other_bullet, "number_not_in_source"),
    ("skill from a different role", skill_from_other_role, "skill_not_in_source"),
    ("changed education", changed_education, "fact_mismatch"),
    ("inflated years in summary", summary_new_number, "number_not_in_source"),
]


async def test_faithful_rewrite_passes(ravi: Profile) -> None:
    assert grounding.check_grounding(faithful(ravi), ravi) == []


async def test_untailored_fallback_passes(ravi: Profile) -> None:
    assert grounding.check_grounding(tailoring.untailored(ravi, []), ravi) == []


@pytest.mark.parametrize(("name", "mutate", "kind"), CASES, ids=[c[0] for c in CASES])
async def test_fabrication_rejected(
    ravi: Profile, name: str, mutate: Callable[[TailoredResume], TailoredResume], kind: str
) -> None:
    issues = grounding.check_grounding(mutate(faithful(ravi)), ravi)
    assert issues, name
    assert kind in {i.kind for i in issues}
    assert all(i.where and i.message for i in issues)


async def test_unknown_role_from_draft_reported(ravi: Profile) -> None:
    draft = RewriteOutput.model_validate(json.loads(FAITHFUL_TEXT))
    draft.experiences.append(RewrittenExperience(experience_id="exp_9", bullets=[]))
    unknown = tailoring.draft_unknown_experiences(ravi, draft)
    issues = grounding.check_grounding(tailoring.assemble(ravi, draft), ravi, unknown)
    assert [i.kind for i in issues] == ["unknown_experience"]


def test_numbers_in() -> None:
    assert grounding.numbers_in("cut by 38% to 2,000,000 a day, p99 from 420 ms") == {
        "38",
        "2000000",
        "99",
        "420",
    }
    assert grounding.numbers_in("Built gRPC APIs in Go") == set()
