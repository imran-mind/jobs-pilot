"""Turn parsed documents into one Profile Context: merge sources, ids, conflicts. Pure code
except the optional `judge` callback used for ambiguous experience pairs."""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from app.agents.profile_ingestion.schemas import ParsedDocument, ParsedExperience
from app.models.profile import (
    Bullet,
    Certification,
    Conflict,
    ConflictOption,
    Contact,
    Education,
    Experience,
    ProfileContent,
    Seniority,
    SourceKind,
)
from app.services.skills import compute_skill_evidence, parse_month, total_years

type Judge = Callable[[ParsedExperience, ParsedExperience], Awaitable[bool]]

_SUFFIXES = re.compile(
    r"\b(private limited|pvt\.? ltd\.?|ltd\.?|limited|inc\.?|llc|gmbh|technologies|technology|"
    r"software|labs|corp\.?|corporation|co\.?|india|solutions)\b"
)
DATE_TOLERANCE_MONTHS = 2
DUPLICATE_BULLET_SIMILARITY = 0.85


def normalize_company(name: str) -> str:
    s = name.lower().replace("&", " and ")
    s = _SUFFIXES.sub(" ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9%+#.]+", text.lower()))


def bullet_similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    if ta <= tb or tb <= ta:
        return 1.0
    return len(ta & tb) / len(ta | tb)


def clean_date(value: str | None) -> str | None:
    ym = parse_month(value)
    return f"{ym[0]:04d}-{ym[1]:02d}" if ym else None


def _month_index(value: str | None, today: date) -> int:
    ym = parse_month(value) or (today.year, today.month)
    return ym[0] * 12 + ym[1] - 1


def dates_overlap(a: ParsedExperience, b: ParsedExperience, today: date) -> bool:
    if not a.start or not b.start:
        return True
    a0, a1 = _month_index(a.start, today), _month_index(a.end, today)
    b0, b1 = _month_index(b.start, today), _month_index(b.end, today)
    return a0 <= b1 + DATE_TOLERANCE_MONTHS and b0 <= a1 + DATE_TOLERANCE_MONTHS


def _month_diff(a: str | None, b: str | None, today: date) -> int:
    if a is None and b is None:
        return 0
    if (a is None) != (b is None):
        return 10_000  # one says current, the other has an end date
    return abs(_month_index(a, today) - _month_index(b, today))


@dataclass
class _Draft:
    resume: ParsedExperience | None
    linkedin: ParsedExperience | None
    conflicts: list[tuple[str, str | None, str | None]] = field(default_factory=list)

    @property
    def primary(self) -> ParsedExperience:
        p = self.resume or self.linkedin
        assert p is not None
        return p


async def pair_experiences(
    resume: list[ParsedExperience],
    linkedin: list[ParsedExperience],
    today: date,
    judge: Judge | None = None,
) -> list[_Draft]:
    drafts: list[_Draft] = [_Draft(r, None) for r in resume]
    unmatched: list[ParsedExperience] = []
    for li in linkedin:
        match: _Draft | None = None
        for d in drafts:
            if d.linkedin is not None or d.resume is None:
                continue
            if normalize_company(d.resume.company) == normalize_company(
                li.company
            ) and dates_overlap(d.resume, li, today):
                match = d
                break
        if match is None and judge is not None:
            for d in drafts:
                if d.linkedin is not None or d.resume is None:
                    continue
                ratio = SequenceMatcher(
                    None, normalize_company(d.resume.company), normalize_company(li.company)
                ).ratio()
                if (
                    ratio >= 0.6
                    and dates_overlap(d.resume, li, today)
                    and await judge(d.resume, li)
                ):
                    match = d
                    break
        if match is None:
            unmatched.append(li)
        else:
            match.linkedin = li
    drafts.extend(_Draft(None, li) for li in unmatched)
    return drafts


def _merge_bullets(primary: list[str], extra: list[str]) -> list[tuple[str, list[SourceKind]]]:
    merged: list[tuple[str, list[SourceKind]]] = [
        (b.strip(), ["resume"]) for b in primary if b.strip()
    ]
    for b in extra:
        b = b.strip()
        if not b:
            continue
        for i, (existing, sources) in enumerate(merged):
            if bullet_similarity(existing, b) >= DUPLICATE_BULLET_SIMILARITY:
                if "linkedin_pdf" not in sources:
                    merged[i] = (existing, [*sources, "linkedin_pdf"])
                break
        else:
            merged.append((b, ["linkedin_pdf"]))
    return merged


def _sort_key(d: _Draft, today: date) -> tuple[int, int]:
    p = d.primary
    return (-_month_index(p.end, today) if p.start else 0, -_month_index(p.start, today))


async def merge_sources(
    resume: ParsedDocument,
    linkedin: ParsedDocument | None,
    today: date,
    judge: Judge | None = None,
) -> ProfileContent:
    li_exps = linkedin.experiences if linkedin else []
    drafts = await pair_experiences(resume.experiences, li_exps, today, judge)
    drafts.sort(key=lambda d: _sort_key(d, today))

    experiences: list[Experience] = []
    conflicts: list[Conflict] = []
    for i, d in enumerate(drafts, 1):
        exp_id = f"exp_{i}"
        p = d.primary
        sources: list[SourceKind] = []
        if d.resume:
            sources.append("resume")
        if d.linkedin:
            sources.append("linkedin_pdf")
        if d.resume and d.linkedin:
            bullets = _merge_bullets(d.resume.bullets, d.linkedin.bullets)
        else:
            src: SourceKind = "resume" if d.resume else "linkedin_pdf"
            bullets = [(b.strip(), [src]) for b in p.bullets if b.strip()]
        skills = list(
            dict.fromkeys([*p.skills, *(d.linkedin.skills if d.linkedin and d.resume else [])])
        )
        experiences.append(
            Experience(
                id=exp_id,
                company=p.company.strip(),
                title=p.title.strip(),
                start=clean_date(p.start),
                end=clean_date(p.end),
                location=(p.location or (d.linkedin.location if d.linkedin else None)),
                bullets=[
                    Bullet(id=f"{exp_id}_b{j}", text=text, sources=srcs)
                    for j, (text, srcs) in enumerate(bullets, 1)
                ],
                skills=skills,
                sources=sources,
            )
        )
        if d.resume and d.linkedin:
            conflicts.extend(_conflicts_for(exp_id, d.resume, d.linkedin, today, len(conflicts)))

    contact = _merge_contact(resume, linkedin)
    content = ProfileContent(
        contact=contact,
        headline=(resume.headline or (linkedin.headline if linkedin else None)),
        summary=(resume.summary or (linkedin.summary if linkedin else None)),
        experiences=experiences,
        education=_education(resume, linkedin),
        certifications=_certifications(resume, linkedin),
        conflicts=conflicts,
    )
    extra = list(dict.fromkeys([*resume.skills, *(linkedin.skills if linkedin else [])]))
    return finalize(content, today, extra_skills=extra)


def finalize(
    content: ProfileContent, today: date, extra_skills: list[str] | None = None
) -> ProfileContent:
    """Recompute derived fields (skills evidence, years, seniority, domains).

    `extra_skills`: skills listed in a skills section (kept even without dated evidence). When
    None (profile edits), previously listed skills are kept instead.
    """
    previous = content.skills
    user_added = [s for s in previous if s.user_added]
    listed = (
        extra_skills
        if extra_skills is not None
        else [s.name for s in previous if not s.user_added and not s.evidence]
    )
    content.skills = compute_skill_evidence(
        content.experiences, today, extra_skills=listed, user_added=user_added
    )
    content.years_experience = total_years(content.experiences, today)
    content.seniority = content.seniority or infer_seniority(content)
    if not content.domains:
        content.domains = infer_domains(content)
    return content


def _conflicts_for(
    exp_id: str, r: ParsedExperience, li: ParsedExperience, today: date, offset: int
) -> list[Conflict]:
    out: list[Conflict] = []

    def add(fld: str, label: str, a: str | None, b: str | None) -> None:
        out.append(
            Conflict(
                id=f"c_{offset + len(out) + 1}",
                field=f"experiences.{exp_id}.{fld}",
                label=label,
                options=[
                    ConflictOption(value=a, source="resume"),
                    ConflictOption(value=b, source="linkedin_pdf"),
                ],
            )
        )

    company = r.company.strip()
    if normalize_title(r.title) != normalize_title(li.title):
        add("title", f"Your title at {company}", r.title.strip(), li.title.strip())
    if _month_diff(r.start, li.start, today) > DATE_TOLERANCE_MONTHS:
        add("start", f"When you started at {company}", clean_date(r.start), clean_date(li.start))
    if _month_diff(r.end, li.end, today) > DATE_TOLERANCE_MONTHS:
        add("end", f"When you left {company}", clean_date(r.end), clean_date(li.end))
    if normalize_company(r.company) != normalize_company(li.company):
        add("company", f"Company name for {company}", company, li.company.strip())
    return out


def _merge_contact(resume: ParsedDocument, linkedin: ParsedDocument | None) -> Contact:
    r = resume.contact
    li = linkedin.contact if linkedin else None
    return Contact(
        name=r.name or (li.name if li else None),
        email=r.email or (li.email if li else None),
        phone=r.phone or (li.phone if li else None),
        location=r.location or (li.location if li else None),
        linkedin_url=r.linkedin_url or (li.linkedin_url if li else None),
    )


def _education(resume: ParsedDocument, linkedin: ParsedDocument | None) -> list[Education]:
    items = list(resume.education)
    for e in linkedin.education if linkedin else []:
        if not any(
            normalize_company(e.institution) == normalize_company(x.institution) for x in items
        ):
            items.append(e)
    return [
        Education(
            id=f"edu_{i}",
            institution=e.institution,
            degree=e.degree,
            start=clean_date(e.start),
            end=clean_date(e.end),
        )
        for i, e in enumerate(items, 1)
    ]


def _certifications(resume: ParsedDocument, linkedin: ParsedDocument | None) -> list[Certification]:
    items = list(resume.certifications)
    for c in linkedin.certifications if linkedin else []:
        if not any(normalize_title(c.name) == normalize_title(x.name) for x in items):
            items.append(c)
    return [
        Certification(
            id=f"cert_{i}", name=c.name, issuer=c.issuer, date=clean_date(c.date) or c.date
        )
        for i, c in enumerate(items, 1)
    ]


_SENIORITY_WORDS: list[tuple[str, Seniority]] = [
    (r"\bintern\b", "intern"),
    (r"\bdirector\b|\bhead of\b|\bvp\b", "director"),
    (r"\bmanager\b|\bem\b", "manager"),
    (r"\bprincipal\b|\barchitect\b", "principal"),
    (r"\bstaff\b", "staff"),
    (r"\bsenior\b|\bsr\.?\b|\blead\b|\bsde ?iii\b|\bsde 3\b", "senior"),
    (r"\bjunior\b|\bjr\.?\b|\bassociate\b|\bgraduate\b", "junior"),
]


def infer_seniority(content: ProfileContent) -> Seniority:
    texts = [content.headline or ""] + (
        [content.experiences[0].title] if content.experiences else []
    )
    for text in texts:
        for pattern, level in _SENIORITY_WORDS:
            if re.search(pattern, text.lower()):
                return level
    years = content.years_experience
    if years < 2:
        return "junior"
    if years < 5:
        return "mid"
    if years < 10:
        return "senior"
    return "staff"


_DOMAIN_WORDS = {
    "backend": r"backend|back-end|api|microservice|server",
    "frontend": r"frontend|front-end|react|ui\b",
    "payments": r"payment|refund|settlement|payout",
    "e-commerce": r"e-?commerce|checkout|order service|cart|marketplace|flipkart",
    "fintech": r"fintech|banking|loan|lending|razorpay",
    "data": r"data pipeline|etl|warehouse|analytics",
    "machine learning": r"machine learning|\bml\b|model training",
    "devops": r"devops|kubernetes|terraform|deploy",
    "mobile": r"android|ios|mobile app",
}


def infer_domains(content: ProfileContent) -> list[str]:
    text = " ".join(
        [content.headline or "", content.summary or ""]
        + [
            f"{e.company} {e.title} " + " ".join(b.text for b in e.bullets)
            for e in content.experiences
        ]
    ).lower()
    return [d for d, pattern in _DOMAIN_WORDS.items() if re.search(pattern, text)][:5]


def apply_resolutions(
    content: ProfileContent, resolutions: dict[str, str | None]
) -> ProfileContent:
    """Apply the user's chosen values for conflicts and clear them."""
    by_id = {c.id: c for c in content.conflicts}
    for conflict_id, value in resolutions.items():
        conflict = by_id.get(conflict_id)
        if conflict is None:
            continue
        _, exp_id, fld = conflict.field.split(".", 2)
        for exp in content.experiences:
            if exp.id == exp_id and fld in {"title", "start", "end", "company"}:
                setattr(exp, fld, value)
        conflict.resolved_value = value
    content.conflicts = [c for c in content.conflicts if c.id not in resolutions]
    return content


def embedding_text(content: ProfileContent) -> str:
    top_skills = ", ".join(s.name for s in content.skills[:15])
    titles = "; ".join(f"{e.title} at {e.company}" for e in content.experiences[:3])
    return "\n".join(
        p for p in [content.headline or "", content.summary or "", top_skills, titles] if p
    )
