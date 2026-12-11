"""Candidate retrieval for matching: vector recall unioned with title recall (docs/agents.md §5)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from bson import ObjectId

from app.config import Settings
from app.db.repositories.jobs import JobRepository
from app.models.job import Job
from app.models.preferences import PreferencesContent
from app.models.profile import Profile
from app.services.scoring import cosine
from app.sources.normalize import normalize_title

_SENIORITY_PREFIX = {"senior", "junior", "lead", "staff", "principal", "sr", "jr"}


@dataclass
class Candidate:
    job: Job
    similarity: float | None


def title_keys(titles: Iterable[str]) -> list[str]:
    """'Senior Backend Engineer' → ['senior backend engineer', 'backend engineer']."""
    keys: list[str] = []
    for t in titles:
        key = normalize_title(t)
        if not key:
            continue
        keys.append(key)
        words = key.split()
        if len(words) > 2 and words[0] in _SENIORITY_PREFIX:
            keys.append(" ".join(words[1:]))
    return list(dict.fromkeys(keys))


async def retrieve_candidates(
    jobs: JobRepository,
    profile: Profile,
    prefs: PreferencesContent,
    exclude_ids: set[ObjectId],
    now: datetime,
    settings: Settings,
) -> list[Candidate]:
    since = now - timedelta(days=settings.match_recent_days)
    found: dict[ObjectId, Candidate] = {}
    if profile.embedding:
        hits = await jobs.vector_search(
            profile.embedding,
            filters={"posted_at": {"$gte": since}},
            limit=settings.match_candidate_limit,
        )
        for job, score in hits:
            # Atlas cosine scores are (1 + cos) / 2.
            found[job.oid] = Candidate(job, 2 * score - 1)
    titles = list(prefs.target_titles) or ([profile.headline] if profile.headline else [])
    for job in await jobs.find_by_title_keys(
        title_keys(titles), since, settings.match_candidate_limit
    ):
        if job.oid in found:
            continue
        sim = (
            cosine(profile.embedding, job.embedding)
            if profile.embedding and job.embedding
            else None
        )
        job.embedding = None
        found[job.oid] = Candidate(job, sim)
    return [
        c
        for jid, c in found.items()
        if jid not in exclude_ids and c.job.posted_at is not None and c.job.posted_at >= since
    ]
