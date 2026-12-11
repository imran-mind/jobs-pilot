from datetime import date

import pytest

from app.agents.profile_ingestion.schemas import ParsedDocument, ParsedExperience
from app.services.profile_merge import apply_resolutions, merge_sources
from tests.helpers import parsed_fixture

pytestmark = pytest.mark.unit
TODAY = date(2026, 12, 11)


async def test_ravi_fixtures_produce_exactly_the_flipkart_title_conflict() -> None:
    content = await merge_sources(
        parsed_fixture("ravi_resume"), parsed_fixture("ravi_linkedin"), TODAY
    )
    assert len(content.experiences) == 3
    assert [c.field for c in content.conflicts] == ["experiences.exp_1.title"]
    c = content.conflicts[0]
    assert c.label == "Your title at Flipkart"
    assert [(o.value, o.source) for o in c.options] == [
        ("SDE III", "resume"),
        ("Senior Software Engineer", "linkedin_pdf"),
    ]
    flipkart = content.experiences[0]
    assert flipkart.company == "Flipkart" and flipkart.sources == ["resume", "linkedin_pdf"]
    # LinkedIn bullets are duplicates of resume bullets: not repeated, but sourced from both.
    assert len(flipkart.bullets) == 4
    assert flipkart.bullets[0].sources == ["resume", "linkedin_pdf"]
    assert [b.id for b in flipkart.bullets] == ["exp_1_b1", "exp_1_b2", "exp_1_b3", "exp_1_b4"]


async def test_resolution_sets_chosen_title_and_clears_conflict() -> None:
    content = await merge_sources(
        parsed_fixture("ravi_resume"), parsed_fixture("ravi_linkedin"), TODAY
    )
    content = apply_resolutions(content, {"c_1": "Senior Software Engineer"})
    assert content.experiences[0].title == "Senior Software Engineer"
    assert content.conflicts == []


async def test_resume_only_has_no_conflicts_and_derived_fields() -> None:
    from app.services.profile_merge import finalize

    content = await merge_sources(parsed_fixture("ravi_resume"), None, TODAY)
    content = finalize(content, TODAY, extra_skills=parsed_fixture("ravi_resume").skills)
    assert content.conflicts == []
    assert content.seniority == "senior"
    assert content.years_experience == 9.6
    assert {"payments", "backend"} <= set(content.domains)
    kafka = next(s for s in content.skills if s.canonical == "kafka")
    assert kafka.evidence == ["exp_1"]
    assert any(s.canonical == "system design" for s in content.skills)  # listed only


def _doc(*exps: ParsedExperience) -> ParsedDocument:
    return ParsedDocument(experiences=list(exps))


@pytest.mark.parametrize(
    ("li_start", "expect_conflict"),
    [("2022-03", False), ("2022-05", False), ("2022-06", True)],
)
async def test_start_date_tolerance_is_two_months(li_start: str, expect_conflict: bool) -> None:
    r = ParsedExperience(company="Acme Pvt Ltd", title="Engineer", start="2022-03", end="2023-01")
    li = ParsedExperience(company="Acme", title="Engineer", start=li_start, end="2023-01")
    content = await merge_sources(_doc(r), _doc(li), TODAY)
    assert len(content.experiences) == 1
    assert bool(content.conflicts) is expect_conflict


async def test_roles_only_in_one_source_are_kept() -> None:
    r = ParsedExperience(company="Acme", title="Engineer", start="2020-01", end="2021-01")
    li = ParsedExperience(company="Globex", title="Engineer", start="2021-02", end=None)
    content = await merge_sources(_doc(r), _doc(li), TODAY)
    assert [(e.company, e.sources) for e in content.experiences] == [
        ("Globex", ["linkedin_pdf"]),
        ("Acme", ["resume"]),
    ]
    assert content.conflicts == []


async def test_ambiguous_company_pair_uses_judge() -> None:
    r = ParsedExperience(company="Flipkart Internet", title="SDE", start="2020-01", end="2021-01")
    li = ParsedExperience(company="Flipkart.com", title="SDE", start="2020-01", end="2021-01")

    async def same(a: ParsedExperience, b: ParsedExperience) -> bool:
        return True

    content = await merge_sources(_doc(r), _doc(li), TODAY, judge=same)
    assert len(content.experiences) == 1
    assert [c.field for c in content.conflicts] == ["experiences.exp_1.company"]
