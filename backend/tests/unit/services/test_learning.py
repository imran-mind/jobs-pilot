import pytest

from app.services.learning import (
    FLOOR,
    MAX_SHIFT,
    FeedbackSignal,
    as_dict,
    learn_weights,
    suggest_exclusions,
)
from app.services.scoring import Weights

pytestmark = pytest.mark.unit
BASE = Weights()


def sig(
    verdict: str,
    reason: str | None = None,
    *,
    skills: int = 80,
    seniority: int = 80,
    domain: int = 60,
    semantic: int = 60,
    company: str = "Acme",
    industry: str | None = None,
) -> FeedbackSignal:
    return FeedbackSignal(
        verdict=verdict,  # type: ignore[arg-type]
        reason=reason,
        breakdown={
            "skills": skills,
            "seniority": seniority,
            "domain": domain,
            "semantic": semantic,
        },
        company=company,
        industry=industry,
    )


def level_sensitive_user(n: int = 10) -> list[FeedbackSignal]:
    """Likes jobs at the right level; passes on great-skill jobs at the wrong level."""
    liked = [sig("liked", seniority=95, skills=70) for _ in range(n)]
    disliked = [sig("disliked", "too_junior", seniority=30, skills=90) for _ in range(n)]
    return liked + disliked


def test_no_change_until_enough_feedback() -> None:
    few = [sig("liked"), sig("liked"), sig("disliked", "too_senior")]
    learned = learn_weights(few, BASE)
    assert learned.weights == BASE and not learned.active and learned.explanations == []
    one_sided = [sig("liked") for _ in range(10)]
    assert learn_weights(one_sided, BASE).weights == BASE


def test_filter_and_company_reasons_do_not_move_weights() -> None:
    rows = [sig("liked") for _ in range(4)] + [
        sig("disliked", r, seniority=10) for r in ("wrong_location", "salary", "company") * 3
    ]
    assert learn_weights(rows, BASE).weights == BASE


def test_learns_that_seniority_matters_and_explains_it() -> None:
    learned = learn_weights(level_sensitive_user(), BASE)
    assert learned.active
    assert learned.weights.seniority > BASE.seniority
    assert learned.weights.skills < BASE.skills
    assert learned.explanations[0].startswith("Seniority fit counts more")
    assert "you passed on 10 jobs at the wrong level" in learned.explanations[0]
    assert any(e.startswith("Skills fit counts less") for e in learned.explanations)


@pytest.mark.parametrize("n", [3, 10, 50, 500])
@pytest.mark.parametrize("extreme", [0, 100])
def test_adjustments_are_bounded_and_sum_to_one(n: int, extreme: int) -> None:
    rows = [
        sig("liked", seniority=extreme, skills=100 - extreme, domain=extreme, semantic=0)
        for _ in range(n)
    ]
    rows += [
        sig("disliked", "other", seniority=100 - extreme, skills=extreme, domain=0, semantic=100)
        for _ in range(n)
    ]
    w = as_dict(learn_weights(rows, BASE).weights)
    base = as_dict(BASE)
    assert abs(sum(w.values()) - 1) < 1e-3
    for c, v in w.items():
        assert v >= FLOOR - 1e-3
        assert abs(v - base[c]) <= MAX_SHIFT + 1e-3


def test_confidence_grows_with_feedback() -> None:
    # Same evidence, more of it: the fit is identical, only confidence differs.
    mild = [sig("liked", seniority=85, skills=78, semantic=62)] * 4 + [
        sig("disliked", "other", seniority=80, skills=80, semantic=60)
    ] * 4
    small = learn_weights(mild, BASE).deltas["seniority"]
    large = learn_weights(mild * 3, BASE).deltas["seniority"]
    assert 0 < small < large <= MAX_SHIFT


def test_suggests_company_and_industry_exclusions() -> None:
    rows = [
        sig("disliked", "company", company="CoinVault", industry="Crypto"),
        sig("disliked", "company", company="coinvault ", industry="crypto"),
        sig("disliked", "company", company="TokenHub", industry="Crypto"),
        sig("disliked", "too_junior", company="ChainX", industry="Crypto"),
        sig("liked", company="Northwind Pay", industry="Fintech"),
    ]
    out = suggest_exclusions(rows, [], [])
    kinds = [(s.kind, s.value, s.evidence) for s in out]
    assert kinds == [
        ("exclude_industry", "Crypto", 2),
        ("exclude_company", "CoinVault", 2),
        ("exclude_company", "TokenHub", 1),
    ]
    assert out[0].message.startswith("Stop showing Crypto companies?")
    assert out[2].message == (
        "Stop showing jobs at TokenHub? You passed on a job there because of the company."
    )


def test_no_suggestion_for_one_industry_company_or_already_excluded() -> None:
    rows = [sig("disliked", "company", company="CoinVault", industry="Crypto")] * 2
    assert [s.kind for s in suggest_exclusions(rows, [], [])] == ["exclude_company"]
    assert suggest_exclusions(rows, ["coinvault"], []) == []
    rows.append(sig("disliked", "company", company="TokenHub", industry="Crypto"))
    assert [s.value for s in suggest_exclusions(rows, ["CoinVault", "TokenHub"], ["CRYPTO"])] == []
