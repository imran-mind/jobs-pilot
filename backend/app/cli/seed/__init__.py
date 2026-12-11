"""Seed data for local dev and e2e (fictional persona: Ravi Menon). JSON fixtures live here."""

import json
from pathlib import Path
from typing import Any

SEED_DIR = Path(__file__).parent


def load(name: str) -> Any:
    return json.loads((SEED_DIR / f"{name}.json").read_text())
