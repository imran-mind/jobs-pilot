"""Skills taxonomy (tech-first) and skill evidence from experience dates. Pure functions."""

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.models.profile import Experience, Skill

TAXONOMY = Path(__file__).resolve().parents[1] / "data" / "skills.yaml"


@dataclass(frozen=True)
class SkillInfo:
    name: str
    canonical: str
    category: str


def slug(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9+#./]+", "-", s)
    return s.strip("-") or "skill"


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


@lru_cache(maxsize=1)
def _index() -> dict[str, SkillInfo]:
    entries = yaml.safe_load(TAXONOMY.read_text())
    index: dict[str, SkillInfo] = {}
    for e in entries:
        info = SkillInfo(name=e["name"], canonical=_key(e["name"]), category=e["category"])
        index[_key(e["name"])] = info
        for alias in e.get("aliases") or []:
            index.setdefault(_key(alias), info)
    return index


def lookup(name: str) -> SkillInfo | None:
    return _index().get(_key(name))


def canonicalize(name: str) -> str:
    """'k8s' -> 'kubernetes', 'Golang' -> 'go'. Unknown skills -> slug of the name."""
    info = lookup(name)
    return info.canonical if info else slug(name)


def display_name(name: str) -> str:
    info = lookup(name)
    return info.name if info else name.strip()


def is_known(name: str) -> bool:
    return lookup(name) is not None


def taxonomy_size() -> int:
    return len({i.canonical for i in _index().values()})


def find_skills_in_text(text: str) -> list[str]:
    """Canonical skills whose name or alias appears as a whole word in text."""
    lowered = f" {text.lower()} "
    found: dict[str, None] = {}
    for key, info in _index().items():
        if len(key) <= 1:
            continue
        pattern = rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])"
        if re.search(pattern, lowered):
            found[info.canonical] = None
    return list(found)


# --- evidence -----------------------------------------------------------------------------


def parse_month(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})", value.strip())
    if not m:
        m2 = re.fullmatch(r"(\d{4})", value.strip())
        return (int(m2.group(1)), 1) if m2 else None
    return int(m.group(1)), int(m.group(2))


def _months(ym: tuple[int, int]) -> int:
    return ym[0] * 12 + (ym[1] - 1)


def _merge(ranges: list[tuple[int, int]]) -> int:
    """Total months covered by inclusive month ranges, overlaps counted once."""
    total = 0
    current: tuple[int, int] | None = None
    for start, end in sorted(ranges):
        if current is None or start > current[1] + 1:
            if current is not None:
                total += current[1] - current[0] + 1
            current = (start, end)
        else:
            current = (current[0], max(current[1], end))
    if current is not None:
        total += current[1] - current[0] + 1
    return total


def experience_range(exp: Experience, today: date) -> tuple[int, int] | None:
    start = parse_month(exp.start)
    if start is None:
        return None
    end = parse_month(exp.end) or (today.year, today.month)
    a, b = _months(start), _months(end)
    return (a, b) if b >= a else None


def total_years(experiences: list[Experience], today: date) -> float:
    ranges = [r for e in experiences if (r := experience_range(e, today))]
    return round(_merge(ranges) / 12, 1)


def compute_skill_evidence(
    experiences: list[Experience],
    today: date,
    extra_skills: list[str] | None = None,
    user_added: list[Skill] | None = None,
) -> list[Skill]:
    """Skills with years_used (overlaps merged), last_used and evidence (experience ids)."""
    by_canonical: dict[str, dict[str, object]] = {}

    def entry(raw: str) -> dict[str, object]:
        canonical = canonicalize(raw)
        return by_canonical.setdefault(
            canonical,
            {"name": display_name(raw), "canonical": canonical, "ranges": [], "evidence": []},
        )

    for exp in experiences:
        mentioned = {canonicalize(s): s for s in exp.skills}
        for bullet in exp.bullets:
            for canonical in find_skills_in_text(bullet.text):
                mentioned.setdefault(canonical, canonical)
        rng = experience_range(exp, today)
        for canonical, raw in mentioned.items():
            e = entry(raw if is_known(raw) or raw != canonical else canonical)
            if rng:
                e["ranges"].append(rng)  # type: ignore[attr-defined]
            if exp.id not in e["evidence"]:  # type: ignore[operator]
                e["evidence"].append(exp.id)  # type: ignore[attr-defined]
    for raw in extra_skills or []:
        entry(raw)

    skills: list[Skill] = []
    for canonical, e in by_canonical.items():
        ranges: list[tuple[int, int]] = e["ranges"]  # type: ignore[assignment]
        last = max((r[1] for r in ranges), default=None)
        last_used = f"{last // 12:04d}-{last % 12 + 1:02d}" if last is not None else None
        skills.append(
            Skill(
                id=f"skill_{slug(canonical).replace('.', '_').replace('/', '_')}",
                name=str(e["name"]),
                canonical=canonical,
                years_used=round(_merge(ranges) / 12, 1) if ranges else 0.0,
                last_used=last_used,
                evidence=list(e["evidence"]),  # type: ignore[call-overload]
            )
        )
    known = {s.canonical for s in skills}
    for s in user_added or []:
        if s.canonical not in known:
            skills.append(s.model_copy(update={"user_added": True}))
    skills.sort(key=lambda s: (-s.years_used, s.name.lower()))
    return skills
