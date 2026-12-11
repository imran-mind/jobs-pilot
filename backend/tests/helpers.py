"""Shared test data builders for the "Ravi Menon" persona."""

import json
from pathlib import Path
from typing import TYPE_CHECKING

from app.agents.profile_ingestion.schemas import ParsedDocument

if TYPE_CHECKING:
    from bson import ObjectId

    from app.models.profile import Profile, ProfileContent

FIXTURES = Path(__file__).parent / "fixtures"
DOCS = FIXTURES / "documents"


def parsed_fixture(name: str) -> ParsedDocument:
    data = json.loads((FIXTURES / "llm" / "profile_ingestion.extract" / f"{name}.json").read_text())
    data.pop("_match", None)
    return ParsedDocument.model_validate(data)


async def ravi_profile_content() -> "ProfileContent":
    """Ravi's merged profile (resume + LinkedIn), as the ingestion graph would build it."""
    from app.services import profile_merge
    from tests.conftest import FIXED_NOW

    today = FIXED_NOW.date()
    content = await profile_merge.merge_sources(
        parsed_fixture("ravi_resume"), parsed_fixture("ravi_linkedin"), today
    )
    resume = parsed_fixture("ravi_resume")
    return profile_merge.finalize(content, today, extra_skills=resume.skills)


async def ravi_profile(user_id: "ObjectId | None" = None) -> "Profile":
    from bson import ObjectId

    from app.models.profile import Profile

    content = await ravi_profile_content()
    return Profile(user_id=user_id or ObjectId(), version=1, **content.model_dump())
