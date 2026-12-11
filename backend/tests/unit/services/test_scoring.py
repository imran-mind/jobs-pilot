from typing import Any

import pytest
from pydantic import ValidationError

from app.models.job import JDAnalysis, SkillRef
from app.models.profile import Profile
from app.services import skills as skill_svc
from app.services.scoring import (
    Breakdown,
    Weights,
    base_score,
    domain_score,
    finalize_score,
    semantic_score,
    seniority_score,
    skills_score,
)
from tests.conftest import FIXED_NOW, make_settings
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit
TODAY = FIXED_NOW.date()


def refs(*names: str) -> list[SkillRef]:
    return [SkillRef(name=n, canonical=skill_svc.canonicalize(n)) for n in names]


def analysis(must: tuple[str, ...] = (), nice: tuple[str, ...] = (), **kw: Any) -> JDAnalysis:
    return JDAnalysis(must_have_skills=refs(*must), nice_to_have_skills=refs(*nice), **kw)


@pytest.fixture
async def ravi() -> Profile:
    return await ravi_profile()


async def test_all_must_haves_met_scores_about_100(ravi: Profile) -> None:
    score, reqs = skills_score(ravi, analysis(("Java", "Kafka", "PostgreSQL")), TODAY)
    assert score == 100
    assert {r.status for r in reqs} == {"met"}
    java = next(r for r in reqs if r.canonical == "java")
    assert java.evidence_ids[0] == "skill_java" and "exp_1" in java.evidence_ids


async def test_none_met_is_low(ravi: Profile) -> None:
    score, reqs = skills_score(ravi, analysis(("React", "TypeScript", "CSS")), TODAY)
    assert score <= 10
    assert {r.status for r in reqs} == {"missing"}


async def test_partial_from_bullet_text(ravi: Profile) -> None:
    bullet = ravi.experiences[0].bullets[0]
    word = "ledger"
    bullet.text = f"Rebuilt the payment {word} for 20M merchants"
    _, reqs = skills_score(ravi, analysis(("Ledger",)), TODAY)
    assert reqs[0].status == "partial" and reqs[0].evidence_ids == [bullet.id]


async def test_must_weighs_more_than_nice(ravi: Profile) -> None:
    must_met, _ = skills_score(ravi, analysis(("Java",), ("React",)), TODAY)
    nice_met, _ = skills_score(ravi, analysis(("React",), ("Java",)), TODAY)
    assert must_met > nice_met
    assert 70 <= must_met <= 80  # 0.75 * 100 (+ recency)
    assert 25 <= nice_met <= 30


async def test_recency_bonus(ravi: Profile) -> None:
    for s in ravi.skills:
        if s.canonical == "java":
            s.last_used = "2019-06"
    old, _ = skills_score(ravi, analysis(("Java",), ("React",)), TODAY)
    for s in ravi.skills:
        if s.canonical == "java":
            s.last_used = "2026-11"
    recent, _ = skills_score(ravi, analysis(("Java",), ("React",)), TODAY)
    assert recent - old == 5


async def test_no_requirements_is_neutral(ravi: Profile) -> None:
    assert skills_score(ravi, analysis(), TODAY)[0] == 60


@pytest.mark.parametrize(
    ("profile_level", "years", "jd_level", "min_years", "expected"),
    [
        ("senior", 8, "senior", None, 100),
        ("senior", 8, "staff", None, 65),
        ("senior", 8, "principal", None, 30),
        ("senior", 8, "director", None, 10),
        ("senior", 8, "mid", None, 80),
        ("senior", 8, "junior", None, 45),
        ("senior", 8, "manager", None, 30),  # IC → manager is one more step
        ("manager", 10, "manager", None, 100),
        ("senior", 8, "senior", 6, 100),
        ("senior", 4, "senior", 6, 60),  # 2 years short
        ("senior", 8, None, None, 70),
        (None, 8, "senior", None, 60),
        ("senior", 3, None, 10, 10),
    ],
)
def test_seniority_distance_table(
    profile_level: str | None,
    years: float,
    jd_level: str | None,
    min_years: float | None,
    expected: int,
) -> None:
    assert seniority_score(profile_level, years, jd_level, min_years) == expected


@pytest.mark.parametrize(
    ("profile", "jd", "expected"),
    [
        (["payments"], ["payments"], 100),
        (["fintech"], ["banking"], 100),  # synonyms
        (["e-commerce"], ["healthcare"], 30),
        ([], ["payments"], 40),
        (["payments"], [], 60),
    ],
)
def test_domain(profile: list[str], jd: list[str], expected: int) -> None:
    assert domain_score(profile, jd) == expected


@pytest.mark.parametrize(
    ("sim", "expected"), [(None, 60), (0.1, 0), (0.2, 0), (0.5, 50), (0.8, 100), (0.95, 100)]
)
def test_semantic_rescale(sim: float | None, expected: int) -> None:
    assert semantic_score(sim) == expected


def test_base_score_uses_weights() -> None:
    b = Breakdown(skills=100, seniority=50, domain=0, semantic=50)
    assert base_score(b, Weights()) == (45 + 10 + 0 + 10)
    assert base_score(b, Weights(skills=1, seniority=0, domain=0, semantic=0)) == 100


@pytest.mark.parametrize(
    ("base", "adj", "stale", "expected"),
    [(80, 5, False, 85), (80, 5, True, 75), (98, 10, False, 100), (5, -15, False, 0)],
)
def test_finalize(base: int, adj: int, stale: bool, expected: int) -> None:
    assert finalize_score(base, adj, is_stale=stale) == expected


def test_settings_weights_must_sum_to_one() -> None:
    make_settings(match_weight_skills=0.5, match_weight_semantic=0.15)
    with pytest.raises(ValidationError, match="sum to 1"):
        make_settings(match_weight_skills=0.9)
