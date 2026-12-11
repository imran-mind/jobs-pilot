import pytest

from tests.evals.feedback.harness import run

pytestmark = pytest.mark.unit


def test_learning_from_feedback_improves_precision() -> None:
    r = run()
    assert r.default_sent > 0 and r.learned_sent > 0
    assert r.learned_precision > r.default_precision
    assert r.explanations
