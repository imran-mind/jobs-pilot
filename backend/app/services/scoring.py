"""Deterministic, explainable scoring (docs/agents.md §5, vision §5.1). Pure functions.

Most of the match % is computed here so it is stable across runs. The LLM may only nudge it
(`finalize_score`), never set it.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.models.job import JDAnalysis, SkillRef
from app.models.profile import Profile, Skill
from app.services.skills import parse_month

ReqKind = Literal["must", "nice"]
ReqStatus = Literal["met", "partial", "missing"]

MUST_WEIGHT = 0.75
NICE_WEIGHT = 0.25
RECENCY_BONUS = 5
RECENT_YEARS = 2
NEUTRAL = 60

LEVELS: dict[str, int] = {
    "intern": 0,
    "junior": 1,
    "mid": 2,
    "senior": 3,
    "staff": 4,
    "principal": 5,
    "manager": 4,
    "director": 6,
}
MANAGER_TRACK = {"manager", "director"}
# Distance (JD level - profile level) → score. Under-qualified hurts more than over-qualified.
DISTANCE_SCORE = {0: 100, 1: 65, 2: 30, -1: 80, -2: 45}
FAR_SCORE = 10

# Domain words that mean the same thing for matching.
DOMAIN_SYNONYMS: dict[str, set[str]] = {
    "fintech": {"payments", "banking", "lending", "finance", "fintech", "insurance"},
    "e-commerce": {"e-commerce", "ecommerce", "retail", "marketplace", "commerce"},
    "healthcare": {"healthcare", "health", "medtech", "healthtech"},
    "infrastructure": {
        "infrastructure",
        "cloud",
        "cloud infrastructure",
        "devops",
        "developer platform",
    },
}


class Requirement(BaseModel):
    text: str
    kind: ReqKind
    canonical: str | None = None
    status: ReqStatus
    evidence_ids: list[str] = []


@dataclass
class Breakdown:
    skills: int
    seniority: int
    domain: int
    semantic: int
    llm_adjustment: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "skills": self.skills,
            "seniority": self.seniority,
            "domain": self.domain,
            "semantic": self.semantic,
            "llm_adjustment": self.llm_adjustment,
        }


@dataclass(frozen=True)
class Weights:
    skills: float = 0.45
    seniority: float = 0.2
    domain: float = 0.15
    semantic: float = 0.2


def clamp(value: float, lo: int = 0, hi: int = 100) -> int:
    return int(max(lo, min(hi, round(value))))


# ---------------------------------------------------------------- skills


def _recent(skill: Skill, today: date) -> bool:
    ym = parse_month(skill.last_used)
    if ym is None:
        return False
    return (today.year - ym[0]) * 12 + (today.month - ym[1]) <= RECENT_YEARS * 12


def _mentions(profile: Profile, ref: SkillRef) -> list[str]:
    """Experience/bullet ids whose text names the skill (evidence for a 'partial')."""
    pattern = re.compile(rf"(?<![\w+#]){re.escape(ref.name.lower())}(?![\w+#])")
    ids: list[str] = []
    for exp in profile.experiences:
        for b in exp.bullets:
            if pattern.search(b.text.lower()):
                ids.append(b.id)
    if profile.summary and pattern.search(profile.summary.lower()):
        ids.append("summary")
    return ids


def requirement_statuses(profile: Profile, analysis: JDAnalysis) -> list[Requirement]:
    by_canonical = {s.canonical: s for s in profile.skills}
    out: list[Requirement] = []
    for kind, refs in (("must", analysis.must_have_skills), ("nice", analysis.nice_to_have_skills)):
        for ref in refs:
            skill = by_canonical.get(ref.canonical)
            if skill is not None:
                out.append(
                    Requirement(
                        text=ref.name,
                        kind=kind,
                        canonical=ref.canonical,
                        status="met",
                        evidence_ids=[skill.id, *skill.evidence],
                    )
                )
                continue
            mentions = _mentions(profile, ref)
            out.append(
                Requirement(
                    text=ref.name,
                    kind=kind,
                    canonical=ref.canonical,
                    status="partial" if mentions else "missing",
                    evidence_ids=mentions,
                )
            )
    return out


def _coverage(reqs: Sequence[Requirement]) -> float | None:
    if not reqs:
        return None
    points = sum(1.0 if r.status == "met" else 0.5 if r.status == "partial" else 0.0 for r in reqs)
    return points / len(reqs)


def skills_score(
    profile: Profile, analysis: JDAnalysis, today: date
) -> tuple[int, list[Requirement]]:
    """0–100: weighted coverage of must-haves (0.75) and nice-to-haves (0.25), plus up to +5
    when the matched must-haves were used in the last 2 years."""
    reqs = requirement_statuses(profile, analysis)
    must = [r for r in reqs if r.kind == "must"]
    nice = [r for r in reqs if r.kind == "nice"]
    must_cov, nice_cov = _coverage(must), _coverage(nice)
    if must_cov is None and nice_cov is None:
        return NEUTRAL, reqs
    if must_cov is None:
        base = 100 * (nice_cov or 0.0)
    elif nice_cov is None:
        base = 100 * must_cov
    else:
        base = 100 * (MUST_WEIGHT * must_cov + NICE_WEIGHT * nice_cov)
    by_canonical = {s.canonical: s for s in profile.skills}
    met_must = [by_canonical[r.canonical] for r in must if r.status == "met" and r.canonical]
    if met_must:
        recent_share = sum(_recent(s, today) for s in met_must) / len(met_must)
        base += RECENCY_BONUS * recent_share
    return clamp(base), reqs


# ---------------------------------------------------------------- seniority


def seniority_score(
    profile_level: str | None,
    profile_years: float,
    jd_level: str | None,
    jd_min_years: float | None,
) -> int:
    """Distance between the profile's level/years and what the JD asks for."""
    scores: list[int] = []
    if jd_level and jd_level in LEVELS:
        if profile_level and profile_level in LEVELS:
            distance = LEVELS[jd_level] - LEVELS[profile_level]
            # Moving from IC to people management is a step even at the same nominal level.
            if (jd_level in MANAGER_TRACK) != (profile_level in MANAGER_TRACK):
                distance += 1 if distance >= 0 else -1
            scores.append(DISTANCE_SCORE.get(distance, FAR_SCORE))
        else:
            scores.append(NEUTRAL)
    if jd_min_years is not None and jd_min_years > 0:
        gap = jd_min_years - profile_years
        if gap <= 0:
            scores.append(100)
        else:
            scores.append(clamp(100 - 20 * gap, 10))
    if not scores:
        return 70
    return min(scores)


# ---------------------------------------------------------------- domain


def _domain_keys(values: Sequence[str]) -> set[str]:
    keys: set[str] = set()
    for v in values:
        low = v.strip().lower()
        if not low:
            continue
        keys.add(low)
        for group, words in DOMAIN_SYNONYMS.items():
            if low in words or low == group:
                keys.add(group)
    return keys


def domain_score(profile_domains: Sequence[str], jd_domains: Sequence[str]) -> int:
    if not jd_domains:
        return NEUTRAL
    if not profile_domains:
        return 40
    return 100 if _domain_keys(profile_domains) & _domain_keys(jd_domains) else 30


# ---------------------------------------------------------------- semantic


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def semantic_score(similarity: float | None, lo: float = 0.2, hi: float = 0.8) -> int:
    """Cosine similarity rescaled to 0–100 (below `lo` → 0, above `hi` → 100)."""
    if similarity is None:
        return NEUTRAL
    return clamp(100 * (similarity - lo) / (hi - lo))


# ---------------------------------------------------------------- combine


def base_score(b: Breakdown, w: Weights) -> int:
    return clamp(
        w.skills * b.skills
        + w.seniority * b.seniority
        + w.domain * b.domain
        + w.semantic * b.semantic
    )


def finalize_score(base: int, adjustment: int, *, is_stale: bool, stale_penalty: int = 10) -> int:
    return clamp(base + adjustment - (stale_penalty if is_stale else 0))


def score_job(
    profile: Profile,
    analysis: JDAnalysis,
    similarity: float | None,
    weights: Weights,
    today: date,
) -> tuple[int, Breakdown, list[Requirement]]:
    skills, reqs = skills_score(profile, analysis, today)
    b = Breakdown(
        skills=skills,
        seniority=seniority_score(
            profile.seniority, profile.years_experience, analysis.seniority, analysis.min_years
        ),
        domain=domain_score(profile.domains, analysis.domain),
        semantic=semantic_score(similarity),
    )
    return base_score(b, weights), b, reqs
