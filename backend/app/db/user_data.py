"""Registry of every place a user's data lives. Export and delete both read it, so a new
collection cannot be forgotten: `tests/integration/api/test_account_data.py` fails when a
collection holds a `user_id` (or the user's id anywhere) and is not registered here.

Product rule 7: delete means delete. See docs/data-model.md → Data deletion.
"""

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class UserCollection:
    name: str
    key: str = "user_id"  # field that holds the user's id
    id_type: Literal["oid", "str"] = "oid"  # GridFS metadata stores it as a string
    export_as: str | None = None  # section name in the export; None = not exported
    omit: tuple[str, ...] = field(default_factory=tuple)  # fields never exported


USER_COLLECTIONS: tuple[UserCollection, ...] = (
    UserCollection("users", key="_id", export_as="user", omit=("agent.next_run_at",)),
    UserCollection("sessions", omit=("token_hash",)),
    UserCollection("documents", export_as="documents", omit=("gridfs_id",)),
    UserCollection("profiles", export_as="profile", omit=("embedding",)),
    UserCollection("profile_versions", export_as="profile_versions", omit=("embedding",)),
    UserCollection("preferences", export_as="preferences"),
    UserCollection("matches", export_as="matches"),
    UserCollection("tailored_resumes", export_as="tailored_resumes", omit=("files",)),
    UserCollection("feedback", export_as="feedback"),
    UserCollection("outreach_drafts", export_as="outreach_drafts"),
    UserCollection("scoring_profiles", export_as="learned_weights"),
    UserCollection("suggestions", export_as="suggestions"),
    UserCollection("skill_insights", export_as="skill_insights"),
    UserCollection("digests", export_as="digests"),
    UserCollection("agent_runs", export_as="agent_runs"),
    UserCollection("llm_usage"),
    UserCollection("rate_limits"),  # per-user counters; also expire on their own
    UserCollection("jobs", key="submitted_by", export_as="submitted_jobs", omit=("embedding",)),
    # GridFS buckets: uploads (resume / LinkedIn PDF) and resumes (tailored PDF / DOCX).
    UserCollection("uploads.files", key="metadata.user_id", id_type="str"),
    UserCollection("resumes.files", key="metadata.user_id", id_type="str"),
)

GRIDFS_BUCKETS: tuple[str, ...] = ("uploads", "resumes")

# Keyed by the user's email, not id (sign-in codes and the rate-limit log).
EMAIL_COLLECTIONS: tuple[str, ...] = ("login_codes", "login_requests")

# LangGraph checkpoints, keyed by thread_id = str(agent_run._id).
CHECKPOINT_COLLECTIONS: tuple[str, ...] = ("checkpoints", "checkpoint_writes")

# Collections that hold no user data (shared job pool metadata, GridFS chunks are removed
# with their files). The registry test checks every other collection is registered above.
NOT_USER_DATA: tuple[str, ...] = ("company_boards", "uploads.chunks", "resumes.chunks")
