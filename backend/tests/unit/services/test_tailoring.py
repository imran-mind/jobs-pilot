import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.agents.tailoring.schemas import RewriteOutput, RewrittenExperience, SourcedLine
from app.models.job import JDAnalysis, SkillRef
from app.models.profile import Profile
from app.services import tailoring
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit

FIXTURE = Path("tests/fixtures/llm/tailoring.rewrite/default.json")


def ref(name: str) -> SkillRef:
    return SkillRef(name=name, canonical=name.lower())


PAYMENTS = JDAnalysis(
    seniority="senior",
    must_have_skills=[ref("Kafka"), ref("Java")],
    nice_to_have_skills=[ref("Redis")],
    domain=["payments"],
    responsibilities=["Build payment status pipelines", "Own services on call"],
)


@pytest.fixture
async def ravi() -> Profile:
    return await ravi_profile()


def draft() -> RewriteOutput:
    return RewriteOutput.model_validate(json.loads(FIXTURE.read_text()))


async def test_select_evidence_ranks_kafka_payments_bullet_first(ravi: Profile) -> None:
    ranked = tailoring.select_evidence(ravi, PAYMENTS)
    bullets = [ev.id for ev in ranked if ev.kind == "bullet"]
    assert bullets[0] == "exp_1_b1"  # Kafka + payment status
    assert bullets.index("exp_1_b3") < bullets.index("exp_3_b2")  # Redis beats Jenkins
    skills = [ev.text for ev in ranked if ev.kind == "skill"]
    assert set(skills[:2]) == {"Kafka", "Java"}


async def test_select_evidence_uses_similarity_and_is_deterministic(ravi: Profile) -> None:
    plain = tailoring.select_evidence(ravi, JDAnalysis())
    assert [e.id for e in plain] == [e.id for e in tailoring.select_evidence(ravi, JDAnalysis())]
    boosted = tailoring.select_evidence(ravi, JDAnalysis(), {"exp_3_b1": 0.9})
    assert boosted[0].id == "exp_3_b1"


async def test_assemble_copies_titles_companies_dates_from_profile(ravi: Profile) -> None:
    resume = tailoring.assemble(ravi, draft())
    by_id = {e.experience_id: e for e in resume.experiences}
    assert [e.experience_id for e in resume.experiences] == ["exp_1", "exp_2", "exp_3"]
    assert (by_id["exp_1"].title, by_id["exp_1"].company) == ("SDE III", "Flipkart")
    assert (by_id["exp_2"].start, by_id["exp_2"].end) == ("2019-07", "2022-02")
    # A role the draft left out keeps its original bullets.
    assert [b.source_ids for b in by_id["exp_3"].bullets] == [["exp_3_b1"], ["exp_3_b2"]]
    assert resume.education[0].institution == "National Institute of Technology Calicut"
    assert resume.headline == ravi.headline
    # Dropped skills are kept, after the ones the draft put first.
    assert resume.skills[:2] == ["Java", "Kafka"] and "Oracle" in resume.skills


async def test_unknown_role_in_draft_is_not_rendered(ravi: Profile) -> None:
    d = draft()
    d.experiences.append(
        RewrittenExperience(
            experience_id="exp_9",
            bullets=[SourcedLine(text="Led payments at Stripe", source_ids=["exp_1_b1"])],
        )
    )
    resume = tailoring.assemble(ravi, d)
    assert "exp_9" not in {e.experience_id for e in resume.experiences}
    assert tailoring.draft_unknown_experiences(ravi, d) == ["exp_9"]


def test_empty_source_ids_rejected() -> None:
    with pytest.raises(ValidationError):
        SourcedLine(text="Built payment systems", source_ids=[])
    with pytest.raises(ValidationError):
        RewriteOutput.model_validate({"summary": [{"text": "x", "source_ids": []}]})


async def test_untailored_only_reorders(ravi: Profile) -> None:
    evidence = tailoring.select_evidence(ravi, PAYMENTS)
    resume = tailoring.untailored(ravi, evidence)
    original = {b.id: b.text for e in ravi.experiences for b in e.bullets}
    for e in resume.experiences:
        for b in e.bullets:
            assert b.text == original[b.source_ids[0]]
    assert resume.experiences[0].bullets[0].source_ids == ["exp_1_b1"]
    assert resume.summary[0].text == ravi.summary
    assert sorted(resume.skills) == sorted(s.name for s in ravi.skills)


async def test_compute_diff_names_change_and_source(ravi: Profile) -> None:
    changes = tailoring.compute_diff(ravi, tailoring.assemble(ravi, draft()))
    whats = [c["what"] for c in changes]
    assert any(str(w).startswith("Moved “Built REST and gRPC APIs") for w in whats)
    assert {
        "what": "Left out 1 bullet less relevant to this job",
        "source": "Flipkart role",
        "source_ids": ["exp_1_b4"],
    } in changes
    assert all(c["source"] for c in changes)


async def test_compute_diff_empty_for_untouched_resume(ravi: Profile) -> None:
    same = tailoring.untailored(ravi, [])
    assert tailoring.compute_diff(ravi, same) == []
