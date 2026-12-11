"""Cover letter and LinkedIn message drafts (S68). Pure functions.

Grounding reuses the tailoring checks (`grounding.check_line`): every sentence cites profile
items, numbers must appear in what it cites, skills must be the person's own. One extra
citable id, `job`, covers sentences that only restate the job (title, company, what the team
does). Lengths are checked too: a LinkedIn connection note is capped at 300 characters.
"""

from app.models.job import JDAnalysis
from app.models.outreach import OutreachContent
from app.models.profile import Profile
from app.models.tailored_resume import GroundingIssue
from app.services import grounding
from app.services import skills as skill_tax
from app.services.tailoring import source_texts

JOB_SOURCE = "job"
MESSAGE_MAX_CHARS = 300
LETTER_MAX_WORDS = 250
LETTER_MIN_SENTENCES = 3


def job_text(title: str, company: str, analysis: JDAnalysis) -> str:
    parts = [f"{title} at {company}."]
    parts += [s.name for s in analysis.must_have_skills + analysis.nice_to_have_skills]
    parts += analysis.responsibilities + analysis.domain
    return " ".join(parts)


def outreach_texts(profile: Profile, job: str) -> dict[str, str]:
    return {**source_texts(profile), JOB_SOURCE: job}


def message_text(content: OutreachContent) -> str:
    return " ".join(s.text.strip() for s in content.linkedin_message)


def letter_body(content: OutreachContent) -> str:
    return "\n\n".join(
        " ".join(s.text.strip() for s in p.sentences) for p in content.cover_letter if p.sentences
    )


def render_letter(content: OutreachContent, company: str, name: str | None) -> str:
    """Greeting and sign-off are added by code; the name is re-added only here (rule 6)."""
    sign = f"\n{name}" if name else ""
    return f"Dear {company} hiring team,\n\n{letter_body(content)}\n\nBest regards,{sign}"


def check_outreach(content: OutreachContent, profile: Profile, job: str) -> list[GroundingIssue]:
    texts = outreach_texts(profile, job)
    profile_skills = {skill_tax.canonicalize(s.name) for s in profile.skills}
    issues: list[GroundingIssue] = []
    sentences = [s for p in content.cover_letter for s in p.sentences]
    for n, line in enumerate(sentences, 1):
        issues += grounding.check_line(line, f"cover letter {n}", profile, texts, profile_skills)
    for n, line in enumerate(content.linkedin_message, 1):
        issues += grounding.check_line(line, f"message {n}", profile, texts, profile_skills)
    if len(sentences) < LETTER_MIN_SENTENCES:
        issues.append(
            GroundingIssue(
                kind="length",
                where="cover letter",
                message=f"Write at least {LETTER_MIN_SENTENCES} sentences",
            )
        )
    words = len(letter_body(content).split())
    if words > LETTER_MAX_WORDS:
        issues.append(
            GroundingIssue(
                kind="length",
                where="cover letter",
                message=f"{words} words; keep it under {LETTER_MAX_WORDS}",
            )
        )
    msg = message_text(content)
    if not msg:
        issues.append(GroundingIssue(kind="length", where="message", message="Write the message"))
    elif len(msg) > MESSAGE_MAX_CHARS:
        issues.append(
            GroundingIssue(
                kind="length",
                where="message",
                message=f"{len(msg)} characters; LinkedIn notes allow {MESSAGE_MAX_CHARS}",
            )
        )
    return issues


def judge_lines(content: OutreachContent) -> str:
    rows: list[str] = []
    sentences = [s for p in content.cover_letter for s in p.sentences]
    rows += [
        f"cover letter {n}: {s.text} (cites {', '.join(s.source_ids)})"
        for n, s in enumerate(sentences, 1)
    ]
    rows += [
        f"message {n}: {s.text} (cites {', '.join(s.source_ids)})"
        for n, s in enumerate(content.linkedin_message, 1)
    ]
    return "\n".join(rows)
