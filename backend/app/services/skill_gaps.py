"""Skill-gap math (S69). Pure: jobs in, gaps out.

A gap is a skill that appears in at least `MIN_COUNT` and `MIN_SHARE` of the jobs the user
liked or applied to, and is nowhere on their profile (skills list or any role's skills).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.models.insights import SkillGap

MIN_JOBS = 3  # fewer liked jobs than this says nothing useful
MIN_COUNT = 2
MIN_SHARE = 0.3
TOP = 3


@dataclass(frozen=True)
class JobSkills:
    """One liked/applied job: (display name, canonical) for must-have and nice-to-have."""

    skills: tuple[tuple[str, str], ...]


def week_start(now: datetime, timezone: str) -> date:
    """Monday of the user's current week."""
    local = now.astimezone(ZoneInfo(timezone)).date()
    return local - timedelta(days=local.weekday())


def gap_message(skill: str, share: float) -> str:
    return f"{skill} appears in {round(share * 100)}% of jobs you liked and isn't on your profile."


def skill_gaps(jobs: list[JobSkills], profile_canonicals: set[str]) -> list[SkillGap]:
    if len(jobs) < MIN_JOBS:
        return []
    counts: Counter[str] = Counter()
    names: dict[str, Counter[str]] = {}
    for job in jobs:
        seen: set[str] = set()
        for name, canonical in job.skills:
            if not canonical or canonical in seen:
                continue
            seen.add(canonical)
            counts[canonical] += 1
            names.setdefault(canonical, Counter())[name] += 1
    out: list[SkillGap] = []
    for canonical, count in counts.items():
        share = count / len(jobs)
        if canonical in profile_canonicals or count < MIN_COUNT or share < MIN_SHARE:
            continue
        skill = names[canonical].most_common(1)[0][0]
        out.append(
            SkillGap(
                skill=skill,
                canonical=canonical,
                count=count,
                share=round(share, 3),
                message=gap_message(skill, share),
            )
        )
    out.sort(key=lambda g: (-g.count, g.skill.lower()))
    return out[:TOP]
