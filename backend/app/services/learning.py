"""Feedback-driven re-ranking (S66, vision §5.2). Pure functions, no I/O.

Two things are learned from a user's 👍 / 👎 / Applied:

1. **Weight adjustments.** For each scoring component (skills, seniority, domain, semantic)
   compare its average score on jobs the user liked with jobs they passed on. Components that
   separate the two better than average gain weight; the others lose it. Every weight stays
   within ±MAX_SHIFT of the default and above FLOOR, and nothing changes until there is enough
   feedback. Each change comes with a plain-English explanation.
2. **Exclusion suggestions.** "Company" as the reason names a company the user dislikes
   (suggest excluding it); the same reason on jobs from two or more companies in one industry
   suggests excluding the industry. The user confirms; nothing is excluded automatically.

Feedback whose reason is about a hard filter (location, salary) or the company is ignored for
weights: those are not scoring problems.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.services.scoring import Weights

COMPONENTS: tuple[str, ...] = ("skills", "seniority", "domain", "semantic")
LABELS = {
    "skills": "Skills fit",
    "seniority": "Seniority fit",
    "domain": "Domain fit",
    "semantic": "Overall similarity",
}
MIN_FEEDBACK = 6  # liked + disliked rows used for weights
MIN_EACH_SIDE = 2
FULL_CONFIDENCE = 30  # rows at which adjustments reach full strength
LEARNING_RATE = 0.3
MAX_SHIFT = 0.10
FLOOR = 0.05
NOTABLE = 0.02  # smallest change worth explaining
INDUSTRY_MIN_COMPANIES = 2

LIKED = {"good_fit", "applied"}
NOT_SCORING_REASONS = {"wrong_location", "salary", "company"}
LEVEL_REASONS = {"too_junior", "too_senior"}

Verdict = Literal["liked", "disliked"]
SuggestionKind = Literal["exclude_company", "exclude_industry"]


@dataclass(frozen=True)
class FeedbackSignal:
    """One match's latest verdict, joined with what the scorer saw."""

    verdict: Verdict
    reason: str | None
    breakdown: dict[str, int]
    company: str
    industry: str | None = None


@dataclass
class Learned:
    weights: Weights
    deltas: dict[str, float]
    explanations: list[str] = field(default_factory=list)
    used: int = 0
    active: bool = False


@dataclass(frozen=True)
class SuggestionDraft:
    kind: SuggestionKind
    value: str
    evidence: int
    message: str


def as_dict(w: Weights) -> dict[str, float]:
    return {c: float(getattr(w, c)) for c in COMPONENTS}


def _bound(raw_deltas: dict[str, float], base: dict[str, float]) -> dict[str, float]:
    """Scale all deltas by one factor so each stays within ±MAX_SHIFT and above FLOOR.

    Raw deltas sum to zero, so scaling keeps the weights summing to one and keeps their
    proportions (the explanation stays true).
    """
    scale = 1.0
    for c, d in raw_deltas.items():
        if d == 0:
            continue
        limit = MAX_SHIFT if d > 0 else min(MAX_SHIFT, base[c] - FLOOR)
        scale = min(scale, limit / abs(d))
    return {c: d * scale for c, d in raw_deltas.items()}


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (4x4; no numpy needed)."""
    n = len(b)
    m = [[*row, b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col and m[col][col]:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col], strict=True)]
    return [m[i][n] / m[i][i] if m[i][i] else 0.0 for i in range(n)]


def implied_weights(rows: Sequence[FeedbackSignal], ridge: float = 1.0) -> dict[str, float]:
    """The weights the user's verdicts imply: a ridge linear fit of liked (1) / passed (0) on
    the four component scores (centred), with negative coefficients treated as zero, then
    normalised to sum to one. Falls back to equal weights if nothing is positive."""
    xs = [[r.breakdown.get(c, 0) / 100 for c in COMPONENTS] for r in rows]
    ys = [1.0 if r.verdict == "liked" else 0.0 for r in rows]
    k = len(COMPONENTS)
    means = [sum(x[j] for x in xs) / len(xs) for j in range(k)]
    y_mean = sum(ys) / len(ys)
    xc = [[x[j] - means[j] for j in range(k)] for x in xs]
    yc = [y - y_mean for y in ys]
    a = [
        [sum(x[i] * x[j] for x in xc) + (ridge / 100 if i == j else 0.0) for j in range(k)]
        for i in range(k)
    ]
    b = [sum(x[i] * y for x, y in zip(xc, yc, strict=True)) for i in range(k)]
    beta = [max(v, 0.0) for v in _solve(a, b)]
    total = sum(beta)
    if total <= 0:
        return dict.fromkeys(COMPONENTS, 1 / k)
    return {c: beta[i] / total for i, c in enumerate(COMPONENTS)}


def learn_weights(signals: Sequence[FeedbackSignal], base: Weights) -> Learned:
    base_w = as_dict(base)
    usable = [s for s in signals if s.reason not in NOT_SCORING_REASONS]
    liked = [s for s in usable if s.verdict == "liked"]
    disliked = [s for s in usable if s.verdict == "disliked"]
    used = len(liked) + len(disliked)
    zero = dict.fromkeys(COMPONENTS, 0.0)
    if used < MIN_FEEDBACK or len(liked) < MIN_EACH_SIDE or len(disliked) < MIN_EACH_SIDE:
        return Learned(weights=base, deltas=zero, used=used)

    target = implied_weights(liked + disliked)
    confidence = min(1.0, used / FULL_CONFIDENCE)
    raw = {c: LEARNING_RATE * confidence * (target[c] - base_w[c]) for c in COMPONENTS}
    drift = sum(raw.values()) / len(raw)  # keep the deltas summing to zero
    raw = {c: v - drift for c, v in raw.items()}
    bounded = _bound(raw, base_w)
    deltas = {c: round(bounded[c], 4) for c in COMPONENTS}
    weights = Weights(**{c: base_w[c] + bounded[c] for c in COMPONENTS})
    return Learned(
        weights=weights,
        deltas=deltas,
        explanations=explain(deltas, usable),
        used=used,
        active=any(abs(d) >= NOTABLE for d in deltas.values()),
    )


def explain(deltas: dict[str, float], signals: Iterable[FeedbackSignal]) -> list[str]:
    reasons: dict[str, int] = defaultdict(int)
    for s in signals:
        if s.verdict == "disliked" and s.reason:
            reasons[s.reason] += 1
    level = sum(reasons[r] for r in LEVEL_REASONS)
    out: list[str] = []
    for c in sorted(COMPONENTS, key=lambda c: -abs(deltas[c])):
        d = deltas[c]
        if abs(d) < NOTABLE:
            continue
        pts = round(abs(d) * 100)
        if d > 0:
            line = f"{LABELS[c]} counts more (+{pts} pts of the match %)"
            if c == "seniority" and level:
                line += f": you passed on {level} job{'s' if level != 1 else ''} at the wrong level"
            elif c == "skills" and reasons["wrong_stack"]:
                n = reasons["wrong_stack"]
                line += f": you passed on {n} job{'s' if n != 1 else ''} with the wrong stack"
            else:
                line += ": it best separates jobs you liked from ones you passed on"
        else:
            line = f"{LABELS[c]} counts less (−{pts} pts): it mattered less in the jobs you picked"
        out.append(line)
    return out


def normalize(value: str) -> str:
    return " ".join(value.strip().lower().split())


def suggest_exclusions(
    signals: Sequence[FeedbackSignal],
    excluded_companies: Iterable[str],
    excluded_industries: Iterable[str],
) -> list[SuggestionDraft]:
    """Suggestions from 'company' reasons, minus anything already excluded."""
    have_companies = {normalize(c) for c in excluded_companies}
    have_industries = {normalize(i) for i in excluded_industries}
    disliked = [s for s in signals if s.verdict == "disliked" and s.reason == "company"]

    companies: dict[str, tuple[str, int]] = {}
    for s in disliked:
        key = normalize(s.company)
        name, n = companies.get(key, (s.company.strip(), 0))
        companies[key] = (name, n + 1)

    by_industry: dict[str, tuple[str, set[str]]] = {}
    for s in disliked:
        if not s.industry or not s.industry.strip():
            continue
        key = normalize(s.industry)
        label, seen = by_industry.get(key, (s.industry.strip(), set()))
        seen.add(normalize(s.company))
        by_industry[key] = (label, seen)

    out: list[SuggestionDraft] = []
    for key, (label, seen) in sorted(by_industry.items()):
        if len(seen) >= INDUSTRY_MIN_COMPANIES and key not in have_industries:
            out.append(
                SuggestionDraft(
                    "exclude_industry",
                    label,
                    len(seen),
                    f"Stop showing {label} companies? You passed on {len(seen)} of them "
                    "because of the company.",
                )
            )
    for key, (name, n) in sorted(companies.items()):
        if key not in have_companies:
            out.append(
                SuggestionDraft(
                    "exclude_company",
                    name,
                    n,
                    f"Stop showing jobs at {name}? You passed on "
                    f"{'a job' if n == 1 else f'{n} jobs'} there because of the company.",
                )
            )
    return out
