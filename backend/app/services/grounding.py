"""Code checks for tailored resumes (docs/agents.md §6, product rule 1: never fabricate).

`check_grounding` runs before the LLM judge and catches what code can catch exactly:
1. every cited id exists in the profile version, and every line cites something;
2. every number in a line appears in the text of the items it cites;
3. every skill in the resume exists in profile.skills (taxonomy-aware), and a skill named in a
   line appears in its cited items (or the cited role's skills);
4. titles, companies and dates match the profile exactly; no invented roles.
Each issue says where and what, so it can be fed back to the rewrite.
"""

import re

from app.agents.tailoring.schemas import GroundingIssue, SourcedLine, TailoredResume
from app.models.profile import Profile
from app.services import skills as skill_tax
from app.services.tailoring import parent_experience, source_texts

_NUMBER = re.compile(r"(?<![a-z])\d+(?:[.,]\d+)*")


def numbers_in(text: str) -> set[str]:
    """'38%' -> {'38'}, '2,000,000' -> {'2000000'}, '4.5x' -> {'4.5'}; 'p99' counts as 99."""
    out = set()
    for m in _NUMBER.findall(text.lower().replace("p99", " 99").replace("p95", " 95")):
        out.add(m.replace(",", ""))
    return out


def _skills_in(text: str) -> set[str]:
    return set(skill_tax.find_skills_in_text(text))


def check_line(
    line: SourcedLine,
    where: str,
    profile: Profile,
    texts: dict[str, str],
    profile_skills: set[str],
) -> list[GroundingIssue]:
    issues: list[GroundingIssue] = []
    if not line.source_ids:
        return [GroundingIssue(kind="missing_source", where=where, message="Cites no profile item")]
    unknown = [i for i in line.source_ids if i not in texts]
    if unknown:
        issues.append(
            GroundingIssue(
                kind="unknown_source",
                where=where,
                message=f"Cites ids that are not in the profile: {', '.join(unknown)}",
            )
        )
    cited = " ".join(texts[i] for i in line.source_ids if i in texts)
    missing_numbers = sorted(numbers_in(line.text) - numbers_in(cited))
    if missing_numbers:
        issues.append(
            GroundingIssue(
                kind="number_not_in_source",
                where=where,
                message=(
                    f"Numbers {', '.join(missing_numbers)} do not appear in the cited items "
                    f"({', '.join(line.source_ids)}); use the exact figures from the source"
                ),
            )
        )
    mentioned = _skills_in(line.text)
    not_in_profile = sorted(mentioned - profile_skills)
    if not_in_profile:
        issues.append(
            GroundingIssue(
                kind="skill_not_in_profile",
                where=where,
                message=f"Mentions skills the person does not have: {', '.join(not_in_profile)}",
            )
        )
    parents = parent_experience(profile)
    allowed = _skills_in(cited)
    for i in line.source_ids:
        if i in parents:
            allowed |= {skill_tax.canonicalize(s) for s in parents[i].skills}
    for s in profile.skills:
        if s.id in line.source_ids:
            allowed.add(skill_tax.canonicalize(s.name))
    if line.source_ids and all(i in ("summary", "headline") for i in line.source_ids):
        allowed |= profile_skills  # the summary may name any skill the person has
    misattributed = sorted((mentioned & profile_skills) - allowed)
    if misattributed:
        issues.append(
            GroundingIssue(
                kind="skill_not_in_source",
                where=where,
                message=(
                    f"Mentions {', '.join(misattributed)}, which the cited items "
                    f"({', '.join(line.source_ids)}) do not show; cite the item that does"
                ),
            )
        )
    return issues


def check_grounding(
    resume: TailoredResume, profile: Profile, unknown_experience_ids: list[str] | None = None
) -> list[GroundingIssue]:
    texts = source_texts(profile)
    profile_skills = {skill_tax.canonicalize(s.name) for s in profile.skills}
    issues: list[GroundingIssue] = []
    for exp_id in unknown_experience_ids or []:
        issues.append(
            GroundingIssue(
                kind="unknown_experience",
                where=exp_id,
                message=f"Role {exp_id} is not in the profile; never add employers or roles",
            )
        )
    for n, line in enumerate(resume.summary, 1):
        issues += check_line(line, f"summary sentence {n}", profile, texts, profile_skills)
    originals = {e.id: e for e in profile.experiences}
    for te in resume.experiences:
        e = originals.get(te.experience_id)
        if e is None:
            issues.append(
                GroundingIssue(
                    kind="unknown_experience",
                    where=te.experience_id,
                    message=f"{te.title} at {te.company} is not in the profile",
                )
            )
            continue
        for field in ("title", "company", "start", "end"):
            if getattr(te, field) != getattr(e, field):
                issues.append(
                    GroundingIssue(
                        kind="fact_mismatch",
                        where=te.experience_id,
                        message=(
                            f"{field} is {getattr(te, field)!r} but the profile says "
                            f"{getattr(e, field)!r}"
                        ),
                    )
                )
        for n, line in enumerate(te.bullets, 1):
            where = f"{te.experience_id} bullet {n}"
            issues += check_line(line, where, profile, texts, profile_skills)
    for name in resume.skills:
        if skill_tax.canonicalize(name) not in profile_skills:
            issues.append(
                GroundingIssue(
                    kind="skill_not_in_profile",
                    where="skills",
                    message=f"{name} is not one of the person's skills",
                )
            )
    if resume.headline != profile.headline:
        issues.append(
            GroundingIssue(
                kind="fact_mismatch", where="headline", message="Headline must match the profile"
            )
        )
    profile_edu = {ed.id: ed for ed in profile.education}
    for ed in resume.education:
        src = profile_edu.get(ed.source_id)
        if src is None or (ed.institution, ed.degree, ed.start, ed.end) != (
            src.institution,
            src.degree,
            src.start,
            src.end,
        ):
            issues.append(
                GroundingIssue(
                    kind="fact_mismatch", where=ed.source_id, message="Education must match"
                )
            )
    profile_certs = {c.id: c for c in profile.certifications}
    for c in resume.certifications:
        src_c = profile_certs.get(c.source_id)
        if src_c is None or (c.name, c.issuer, c.date) != (src_c.name, src_c.issuer, src_c.date):
            issues.append(
                GroundingIssue(
                    kind="fact_mismatch", where=c.source_id, message="Certification must match"
                )
            )
    return issues
