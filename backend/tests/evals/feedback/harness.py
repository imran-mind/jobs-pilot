"""Feedback re-ranking eval (S66): does learning from feedback raise precision?

Trains on the first half of `labelled.jsonl` (the verdicts the user gave), then scores the
second half with default and learned weights and compares precision at the bar: of the jobs
that would be sent (score ≥ bar), how many did the user actually like?

    uv run python -m tests.evals.feedback.harness
"""

import json
from dataclasses import dataclass
from pathlib import Path

from app.services import learning, scoring
from app.services.learning import FeedbackSignal

LABELLED = Path(__file__).with_name("labelled.jsonl")
BAR = 75


@dataclass
class Result:
    default_precision: float
    learned_precision: float
    default_sent: int
    learned_sent: int
    weights: dict[str, float]
    explanations: list[str]


def load() -> list[dict]:
    return [json.loads(line) for line in LABELLED.read_text().splitlines() if line.strip()]


def precision(rows: list[dict], w: scoring.Weights, bar: int = BAR) -> tuple[float, int]:
    sent = [r for r in rows if scoring.base_score(scoring.Breakdown(**r["breakdown"]), w) >= bar]
    if not sent:
        return 0.0, 0
    return sum(r["liked"] for r in sent) / len(sent), len(sent)


def run() -> Result:
    rows = load()
    train, test = rows[: len(rows) // 2], rows[len(rows) // 2 :]
    signals = [
        FeedbackSignal(
            verdict="liked" if r["liked"] else "disliked",
            reason=r["reason"],
            breakdown=r["breakdown"],
            company="Fictional Co",
        )
        for r in train
    ]
    learned = learning.learn_weights(signals, scoring.Weights())
    p0, n0 = precision(test, scoring.Weights())
    p1, n1 = precision(test, learned.weights)
    return Result(p0, p1, n0, n1, learning.as_dict(learned.weights), learned.explanations)


def main() -> None:
    r = run()
    print(
        f"precision@{BAR}: default {r.default_precision:.2f} ({r.default_sent} sent)"
        f" -> learned {r.learned_precision:.2f} ({r.learned_sent} sent)"
    )
    print("weights:", {k: round(v, 3) for k, v in r.weights.items()})
    for e in r.explanations:
        print(" -", e)


if __name__ == "__main__":
    main()
