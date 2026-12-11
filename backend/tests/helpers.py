"""Shared test data builders for the "Ravi Menon" persona."""

import json
from pathlib import Path

from app.agents.profile_ingestion.schemas import ParsedDocument

FIXTURES = Path(__file__).parent / "fixtures"
DOCS = FIXTURES / "documents"


def parsed_fixture(name: str) -> ParsedDocument:
    data = json.loads((FIXTURES / "llm" / "profile_ingestion.extract" / f"{name}.json").read_text())
    data.pop("_match", None)
    return ParsedDocument.model_validate(data)
