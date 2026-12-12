"""Regenerate `labelled.jsonl`: synthetic feedback from a fictional Ravi Menon (S66 eval).

Ravi cares more about level and domain than the default weights assume: he passes on
strong-skill jobs at the wrong level ("too_junior"/"too_senior") and on off-domain ones.
His hidden preference decides each verdict; the learner only sees verdicts and reasons.

    uv run python -m tests.evals.feedback.make_labelled
"""

import json
import random
from pathlib import Path

HIDDEN = {"skills": 0.25, "seniority": 0.40, "domain": 0.20, "semantic": 0.15}
LIKE_AT = 70
OUT = Path(__file__).with_name("labelled.jsonl")


def main(n: int = 160, seed: int = 7) -> None:
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        b = {
            "skills": rng.randint(45, 100),
            "seniority": rng.choice([10, 30, 45, 65, 80, 100]),
            "domain": rng.choice([20, 40, 60, 80, 100]),
            "semantic": rng.randint(35, 95),
        }
        utility = sum(HIDDEN[c] * b[c] for c in HIDDEN) + rng.gauss(0, 4)
        liked = utility >= LIKE_AT
        reason = None
        if not liked:
            if b["seniority"] <= 45:
                reason = rng.choice(["too_junior", "too_senior"])
            elif b["skills"] < 65:
                reason = "wrong_stack"
            else:
                reason = "other"
        rows.append({"id": f"fb{i:03d}", "liked": liked, "reason": reason, "breakdown": b})
    OUT.write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
