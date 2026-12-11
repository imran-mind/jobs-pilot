import operator
from typing import Annotated, Any, TypedDict


class DigestState(TypedDict, total=False):
    user_id: str
    digest_date: str  # local delivery date, YYYY-MM-DD
    digest_id: str
    skip: bool  # already sent (or skipped) for this date
    match_ids: list[str]  # ranked, at or above the bar, capped
    jobs_checked: int
    tailor_targets: list[str]  # top K match ids to tailor before sending
    tailored: Annotated[list[str], operator.add]  # match ids with a ready/fallback resume
    tailor_failed: Annotated[list[str], operator.add]
    email: dict[str, Any]
    status: str  # sent | skipped_empty | already_done
    stats: dict[str, Any]
    output_ref: dict[str, Any]


class TailorTask(TypedDict):
    user_id: str
    match_id: str
