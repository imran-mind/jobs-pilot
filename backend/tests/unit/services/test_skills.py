from datetime import date

import pytest

from app.models.profile import Bullet, Experience, Skill
from app.services.skills import canonicalize, compute_skill_evidence, taxonomy_size, total_years

pytestmark = pytest.mark.unit
TODAY = date(2026, 12, 11)


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("k8s", "kubernetes"),
        ("Golang", "go"),
        ("  JAVA ", "java"),
        ("Postgres", "postgresql"),
        ("node.js", "node.js"),
        ("Spring-Boot", "spring boot"),
        ("Apache Kafka", "kafka"),
        ("Quantum Basket Weaving", "quantum-basket-weaving"),
    ],
)
def test_canonicalize_aliases_and_unknown(raw: str, canonical: str) -> None:
    assert canonicalize(raw) == canonical


def test_taxonomy_has_about_300_skills() -> None:
    assert taxonomy_size() >= 280


def exp(
    id: str, start: str, end: str | None, skills: list[str], bullets: list[str] | None = None
) -> Experience:
    return Experience(
        id=id,
        company="X",
        title="Engineer",
        start=start,
        end=end,
        skills=skills,
        bullets=[Bullet(id=f"{id}_b{i}", text=t) for i, t in enumerate(bullets or [], 1)],
    )


def test_overlapping_ranges_not_double_counted() -> None:
    skills = compute_skill_evidence(
        [
            exp("exp_1", "2020-01", "2021-12", ["Java"]),
            exp("exp_2", "2021-01", "2022-12", ["java"]),
        ],
        TODAY,
    )
    java = next(s for s in skills if s.canonical == "java")
    assert java.years_used == 3.0
    assert java.evidence == ["exp_1", "exp_2"]
    assert java.last_used == "2022-12"


def test_current_role_counts_to_today() -> None:
    skills = compute_skill_evidence([exp("exp_1", "2022-03", None, ["k8s"])], TODAY)
    k8s = skills[0]
    assert k8s.canonical == "kubernetes" and k8s.name == "Kubernetes"
    assert k8s.last_used == "2026-12"
    assert k8s.years_used == round(58 / 12, 1)


def test_skills_found_in_bullets_and_unknown_kept() -> None:
    skills = compute_skill_evidence(
        [exp("exp_1", "2020-01", "2020-12", ["Underwater Welding"], ["Built consumers on Kafka"])],
        TODAY,
    )
    canon = {s.canonical for s in skills}
    assert {"kafka", "underwater-welding"} <= canon


def test_user_added_skills_kept() -> None:
    added = Skill(id="skill_rust", name="Rust", canonical="rust", user_added=True)
    skills = compute_skill_evidence([], TODAY, user_added=[added])
    assert skills == [added]


def test_total_years_merges_overlaps() -> None:
    assert (
        total_years(
            [
                exp("a", "2017-06", "2019-06", []),
                exp("b", "2019-07", "2022-02", []),
                exp("c", "2022-03", None, []),
            ],
            TODAY,
        )
        == 9.6
    )
