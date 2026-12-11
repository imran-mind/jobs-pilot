"""Adversarial grounding for outreach drafts (S68). Reuses the tailoring checks, so the same
fabrications are caught in letters and messages."""

import json
from pathlib import Path

import pytest

from app.models.job import JDAnalysis, SkillRef
from app.models.outreach import OutreachContent, OutreachParagraph
from app.models.profile import Profile
from app.models.tailored_resume import SourcedLine
from app.services.outreach import (
    MESSAGE_MAX_CHARS,
    check_outreach,
    job_text,
    message_text,
    render_letter,
)
from tests.helpers import ravi_profile

pytestmark = pytest.mark.unit
FIXTURE = Path("tests/fixtures/llm/outreach.draft/default.json")
JOB = job_text(
    "Senior Backend Engineer",
    "Northwind Pay",
    JDAnalysis(
        must_have_skills=[
            SkillRef(name="Java", canonical="java"),
            SkillRef(name="Kafka", canonical="kafka"),
        ],
        responsibilities=["Own the ledger service"],
        domain=["fintech"],
    ),
)


@pytest.fixture
async def profile() -> Profile:
    return await ravi_profile()


def good() -> OutreachContent:
    return OutreachContent.model_validate(json.loads(FIXTURE.read_text()))


def with_letter_line(text: str, ids: list[str]) -> OutreachContent:
    c = good()
    c.cover_letter.append(OutreachParagraph(sentences=[SourcedLine(text=text, source_ids=ids)]))
    return c


async def test_fixture_draft_is_grounded(profile: Profile) -> None:
    assert check_outreach(good(), profile, JOB) == []


@pytest.mark.parametrize(
    ("text", "ids", "kind"),
    [
        ("I cut duplicate refunds by 45%.", ["exp_1_b1"], "number_not_in_source"),
        ("I have 12 years of backend experience.", ["summary"], "number_not_in_source"),
        ("I run Rust services in production.", ["exp_1_b1"], "skill_not_in_profile"),
        ("I'm strong in Rust, which your team uses.", ["job"], "skill_not_in_profile"),
        ("I built gRPC APIs at Flipkart.", ["exp_1_b1"], "skill_not_in_source"),
        ("I led a team of 20 at Google.", ["exp_9_b1"], "unknown_source"),
    ],
)
async def test_fabrications_are_caught(
    profile: Profile, text: str, ids: list[str], kind: str
) -> None:
    kinds = {i.kind for i in check_outreach(with_letter_line(text, ids), profile, JOB)}
    assert kind in kinds


async def test_message_length_and_presence(profile: Profile) -> None:
    long = good()
    long.linkedin_message = [
        SourcedLine(text="I build Kafka consumers at Flipkart. " * 10, source_ids=["exp_1"])
    ]
    issues = check_outreach(long, profile, JOB)
    assert any(i.kind == "length" and i.where == "message" for i in issues)
    assert len(message_text(good())) <= MESSAGE_MAX_CHARS
    empty = good()
    empty.linkedin_message = []
    assert any(i.where == "message" for i in check_outreach(empty, profile, JOB))


async def test_letter_too_short_or_long(profile: Profile) -> None:
    short = good()
    short.cover_letter = short.cover_letter[:1]
    short.cover_letter[0].sentences = short.cover_letter[0].sentences[:1]
    assert any(i.where == "cover letter" for i in check_outreach(short, profile, JOB))
    long = with_letter_line("I like owning services end to end. " * 40, ["summary"])
    assert any("words" in i.message for i in check_outreach(long, profile, JOB))


def test_render_adds_greeting_and_name_only_at_render() -> None:
    text = render_letter(good(), "Northwind Pay", "Ravi Menon")
    assert text.startswith("Dear Northwind Pay hiring team,\n\nI'm applying")
    assert text.endswith("Best regards,\nRavi Menon")
    assert text.count("\n\n") == 4  # greeting, 3 paragraphs, sign-off
