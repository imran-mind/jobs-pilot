"""The eval harness runs in CI (deterministic). Its numbers are reported, not asserted."""

import pytest

from tests.evals.matching import harness


async def test_labelled_set_is_complete_and_scores() -> None:
    cases = harness.load_cases()
    assert len(cases) >= 40
    assert len({c.id for c in cases}) == len(cases)
    assert {c.label for c in cases} == {"good", "bad"}
    assert {c.region for c in cases} >= {"India", "US", "EU", "Remote"}

    scored, text = await harness.run()
    assert all(0 <= s.score <= 100 for s in scored)
    for bar in harness.BARS:
        m = harness.metrics(scored, bar)
        assert m.tp + m.fp + m.fn + m.tn == len(cases)
        assert f"| {bar} |" in text


def test_metrics_counts() -> None:
    case = harness.load_cases()[0]
    good_hi = harness.Scored(case, 80)
    bad = harness.Case(**{**case.__dict__, "label": "bad"})
    m = harness.metrics([good_hi, harness.Scored(bad, 80), harness.Scored(case, 50)], 75)
    assert (m.tp, m.fp, m.fn, m.tn) == (1, 1, 1, 0)
    assert m.precision == 0.5 and m.recall == 0.5


@pytest.mark.llm_eval
async def test_full_mode_with_live_llm() -> None:  # pragma: no cover - opt-in
    _, text = await harness.run(full=True)
    print(text)
