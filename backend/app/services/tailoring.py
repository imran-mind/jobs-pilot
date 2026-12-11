"""Pure helpers for the tailoring graph: evidence ranking, assembly, fallback and diff.

Rule 1 (never fabricate) is enforced in two places: `assemble` copies every fact that must not
change (titles, companies, dates, education, certifications) from the profile, and
`app/services/grounding.py` checks every line against the items it cites.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.agents.tailoring.schemas import (
    RewriteOutput,
    SourcedLine,
    TailoredCertification,
    TailoredEducation,
    TailoredExperience,
    TailoredResume,
)
from app.models.job import JDAnalysis
from app.models.profile import Experience, Profile
from app.services import skills as skill_tax

KEYWORD_WEIGHT = 0.7
SIMILARITY_WEIGHT = 0.3
_WORD = re.compile(r"[a-z0-9+#.]+")
_STOP = {
    "and", "the", "with", "for", "from", "into", "that", "this", "our", "you", "your", "are",
    "was", "were", "will", "a", "an", "of", "to", "in", "on", "by", "as", "at", "or", "is",
}  # fmt: skip


@dataclass(frozen=True)
class Evidence:
    """A profile item ranked by relevance to the job."""

    id: str
    kind: str  # "bullet" | "skill"
    text: str
    experience_id: str | None
    score: float


# ---------------------------------------------------------------- sources


def _exp_text(e: Experience) -> str:
    parts = [e.title, e.company, e.start or "", e.end or "present", e.location or ""]
    return " ".join(p for p in parts if p)


def source_texts(profile: Profile) -> dict[str, str]:
    """Every citable id -> the text a line citing it may draw on."""
    out: dict[str, str] = {}
    if profile.summary:
        out["summary"] = profile.summary
    if profile.headline:
        out["headline"] = profile.headline
    for e in profile.experiences:
        out[e.id] = _exp_text(e)
        for b in e.bullets:
            out[b.id] = b.text
    for ed in profile.education:
        out[ed.id] = " ".join(p for p in (ed.degree, ed.institution, ed.start, ed.end) if p)
    for c in profile.certifications:
        out[c.id] = " ".join(p for p in (c.name, c.issuer, c.date) if p)
    for s in profile.skills:
        years = f"{s.years_used:g} years" if s.years_used else ""
        out[s.id] = f"{s.name} {years}".strip()
    return out


def parent_experience(profile: Profile) -> dict[str, Experience]:
    """id of an experience or one of its bullets -> that experience."""
    out: dict[str, Experience] = {}
    for e in profile.experiences:
        out[e.id] = e
        for b in e.bullets:
            out[b.id] = e
    return out


def experience_label(e: Experience) -> str:
    return f"{e.company} role"


def source_label(profile: Profile, source_id: str) -> str:
    """Human name of a cited item, e.g. 'Flipkart role', 'your summary'."""
    parents = parent_experience(profile)
    if source_id in parents:
        return experience_label(parents[source_id])
    if source_id in ("summary", "headline"):
        return f"your {source_id}"
    for s in profile.skills:
        if s.id == source_id:
            return f"your {s.name} skill"
    for ed in profile.education:
        if ed.id == source_id:
            return ed.institution
    for c in profile.certifications:
        if c.id == source_id:
            return c.name
    return source_id


# ---------------------------------------------------------------- evidence


def _tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 1 and w not in _STOP}


def job_keywords(analysis: JDAnalysis) -> tuple[set[str], set[str], set[str]]:
    """(must-have canonical skills, nice-to-have canonical skills, responsibility words)."""
    must = {skill_tax.canonicalize(s.canonical or s.name) for s in analysis.must_have_skills}
    nice = {skill_tax.canonicalize(s.canonical or s.name) for s in analysis.nice_to_have_skills}
    words: set[str] = set()
    for r in analysis.responsibilities:
        words |= _tokens(r)
    return must, nice, words


def keyword_score(text: str, item_skills: Sequence[str], analysis: JDAnalysis) -> float:
    """0..1: must-have skills count most, then nice-to-haves, then responsibility words."""
    must, nice, words = job_keywords(analysis)
    found = set(skill_tax.find_skills_in_text(text)) | {
        skill_tax.canonicalize(s) for s in item_skills
    }
    score = 0.0
    if must:
        score += 0.6 * len(found & must) / len(must)
    if nice:
        score += 0.25 * len(found & nice) / len(nice)
    if words:
        score += 0.15 * min(1.0, len(_tokens(text) & words) / max(3, len(words) // 4))
    return min(1.0, score)


def select_evidence(
    profile: Profile,
    analysis: JDAnalysis,
    similarity: Mapping[str, float] | None = None,
) -> list[Evidence]:
    """Profile bullets and skills ranked by relevance to the job, best first.

    `similarity` maps item id -> cosine similarity with the job (from embeddings); missing ids
    count as 0. Ties keep profile order, so the ranking is deterministic.
    """
    sims = similarity or {}
    items: list[tuple[float, int, Evidence]] = []
    order = 0
    for e in profile.experiences:
        for b in e.bullets:
            kw = keyword_score(b.text, [], analysis)
            score = KEYWORD_WEIGHT * kw + SIMILARITY_WEIGHT * max(0.0, sims.get(b.id, 0.0))
            items.append((score, order, Evidence(b.id, "bullet", b.text, e.id, round(score, 4))))
            order += 1
    for s in profile.skills:
        kw = keyword_score(s.name, [s.name], analysis)
        score = KEYWORD_WEIGHT * kw + SIMILARITY_WEIGHT * max(0.0, sims.get(s.id, 0.0))
        items.append((score, order, Evidence(s.id, "skill", s.name, None, round(score, 4))))
        order += 1
    items.sort(key=lambda t: (-t[0], t[1]))
    return [ev for _, _, ev in items]


# ---------------------------------------------------------------- assembly


def _copied_sections(
    profile: Profile,
) -> tuple[list[TailoredEducation], list[TailoredCertification]]:
    education = [
        TailoredEducation(
            source_id=ed.id,
            institution=ed.institution,
            degree=ed.degree,
            start=ed.start,
            end=ed.end,
        )
        for ed in profile.education
    ]
    certs = [
        TailoredCertification(source_id=c.id, name=c.name, issuer=c.issuer, date=c.date)
        for c in profile.certifications
    ]
    return education, certs


def _profile_skill_names(profile: Profile) -> dict[str, str]:
    return {skill_tax.canonicalize(s.name): s.name for s in profile.skills}


def assemble(profile: Profile, draft: RewriteOutput) -> TailoredResume:
    """Build the stored resume from the LLM draft, copying facts from the profile.

    Roles stay in profile (chronological) order with title, company and dates from the profile.
    A role the draft leaves out keeps its original bullets. Draft roles that don't exist in the
    profile are kept out here and reported by the verifier via `draft_unknown_experiences`.
    """
    by_id = {r.experience_id: r for r in draft.experiences}
    experiences = []
    for e in profile.experiences:
        rewritten = by_id.get(e.id)
        bullets = (
            rewritten.bullets
            if rewritten is not None and rewritten.bullets
            else [SourcedLine(text=b.text, source_ids=[b.id]) for b in e.bullets]
        )
        experiences.append(
            TailoredExperience(
                experience_id=e.id,
                title=e.title,
                company=e.company,
                start=e.start,
                end=e.end,
                location=e.location,
                bullets=bullets,
            )
        )
    known = _profile_skill_names(profile)
    skills: list[str] = []
    for name in draft.skills:
        # Display the profile's own name for a skill; unknown names are kept so the verifier
        # can reject them rather than silently hiding an LLM that invents skills.
        display = known.get(skill_tax.canonicalize(name), name.strip())
        if display and display not in skills:
            skills.append(display)
    for name in known.values():  # skills the draft dropped go last, never lost
        if name not in skills:
            skills.append(name)
    education, certs = _copied_sections(profile)
    return TailoredResume(
        headline=profile.headline,
        summary=draft.summary,
        experiences=experiences,
        skills=skills,
        education=education,
        certifications=certs,
    )


def draft_unknown_experiences(profile: Profile, draft: RewriteOutput) -> list[str]:
    known = {e.id for e in profile.experiences}
    return [r.experience_id for r in draft.experiences if r.experience_id not in known]


def untailored(profile: Profile, evidence: Sequence[Evidence]) -> TailoredResume:
    """Fallback: the original resume, only reordered (bullets and skills by relevance)."""
    rank = {ev.id: i for i, ev in enumerate(evidence)}
    experiences = []
    for e in profile.experiences:
        bullets = sorted(e.bullets, key=lambda b: rank.get(b.id, len(rank)))
        experiences.append(
            TailoredExperience(
                experience_id=e.id,
                title=e.title,
                company=e.company,
                start=e.start,
                end=e.end,
                location=e.location,
                bullets=[SourcedLine(text=b.text, source_ids=[b.id]) for b in bullets],
            )
        )
    skills = [s.name for s in sorted(profile.skills, key=lambda s: rank.get(s.id, len(rank)))]
    summary = [SourcedLine(text=profile.summary, source_ids=["summary"])] if profile.summary else []
    education, certs = _copied_sections(profile)
    return TailoredResume(
        headline=profile.headline,
        summary=summary,
        experiences=experiences,
        skills=skills,
        education=education,
        certifications=certs,
    )


# ---------------------------------------------------------------- diff


def _short(text: str, n: int = 60) -> str:
    text = text.strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def compute_diff(profile: Profile, resume: TailoredResume) -> list[dict[str, object]]:
    """Plain-language changes, each with its source: {what, source, source_ids}."""
    changes: list[dict[str, object]] = []
    original_summary = (profile.summary or "").strip()
    new_summary = " ".join(line.text for line in resume.summary).strip()
    if new_summary and new_summary != original_summary:
        ids = sorted({i for line in resume.summary for i in line.source_ids})
        changes.append(
            {
                "what": "Rewrote the summary to lead with what this job asks for",
                "source": ", ".join(dict.fromkeys(source_label(profile, i) for i in ids)),
                "source_ids": ids,
            }
        )
    originals = {e.id: e for e in profile.experiences}
    bullet_text = {b.id: b.text for e in profile.experiences for b in e.bullets}
    for te in resume.experiences:
        e = originals.get(te.experience_id)
        if e is None or not e.bullets:
            continue
        label = experience_label(e)
        if te.bullets:
            first = te.bullets[0]
            if e.bullets[0].id not in first.source_ids:
                changes.append(
                    {
                        "what": f"Moved “{_short(first.text)}” to the top",
                        "source": label,
                        "source_ids": first.source_ids,
                    }
                )
        for line in te.bullets:
            originals_text = [bullet_text[i] for i in line.source_ids if i in bullet_text]
            if originals_text and line.text.strip() not in (t.strip() for t in originals_text):
                changes.append(
                    {
                        "what": f"Reworded “{_short(originals_text[0])}”",
                        "source": label,
                        "source_ids": line.source_ids,
                    }
                )
        cited = {i for line in te.bullets for i in line.source_ids}
        dropped = [b for b in e.bullets if b.id not in cited]
        if dropped:
            n = len(dropped)
            changes.append(
                {
                    "what": f"Left out {n} bullet{'s' if n > 1 else ''} less relevant to this job",
                    "source": label,
                    "source_ids": [b.id for b in dropped],
                }
            )
    original_skills = [s.name for s in profile.skills]
    if resume.skills[:5] != original_skills[:5]:
        top = ", ".join(resume.skills[:3])
        changes.append(
            {"what": f"Put {top} first in Skills", "source": "your skills", "source_ids": []}
        )
    return changes
