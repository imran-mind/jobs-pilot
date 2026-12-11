from datetime import datetime
from typing import Literal

from pydantic import BaseModel

UsageRange = Literal["month"]


class UsageTotals(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class UsageModelRow(UsageTotals):
    model: str


class UsageGraphRow(UsageTotals):
    graph: str
    models: list[UsageModelRow] = []


class UsageOut(UsageTotals):
    range: UsageRange
    since: datetime
    by_graph: list[UsageGraphRow] = []
