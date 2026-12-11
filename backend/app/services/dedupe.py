"""Cross-source dedupe and repost detection (docs/job-sources.md, vision §5.3).

Pure comparison functions plus `apply_dedupe`, which marks duplicates in the repository.
"""

import re
from difflib import SequenceMatcher

from app.db.repositories.jobs import JobRepository
from app.models.job import Job

TITLE_THRESHOLD = 0.9
DESCRIPTION_THRESHOLD = 0.85
SHINGLE_SIZE = 5

# Higher wins: ATS boards have the direct apply link; aggregators redirect.
SOURCE_RANK = {
    "greenhouse": 3,
    "lever": 3,
    "ashby": 3,
    "fixtures": 2,
    "user_submitted": 1,
    "adzuna": 0,
}
_SENIORITY_WORDS = {
    "intern",
    "junior",
    "mid",
    "senior",
    "staff",
    "principal",
    "lead",
    "head",
    "director",
    "manager",
    "i",
    "ii",
    "iii",
    "iv",
}


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _seniority(title_normalized: str) -> set[str]:
    return set(title_normalized.split()) & _SENIORITY_WORDS


def shingles(text: str, k: int = SHINGLE_SIZE) -> set[str]:
    words = re.findall(r"[a-z0-9+#]+", text.lower())
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def description_similarity(a: str, b: str) -> float:
    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _primary_place(job: Job) -> str:
    if not job.locations:
        return ""
    loc = job.locations[0]
    return (loc.city or loc.country_code or loc.region or "").lower()


def is_duplicate(a: Job, b: Job) -> bool:
    """Same fingerprint, or same company + near-identical title + near-identical description
    in the same place with the same seniority."""
    if a.fingerprint and a.fingerprint == b.fingerprint:
        return True
    if a.company_normalized != b.company_normalized or not a.company_normalized:
        return False
    if _primary_place(a) != _primary_place(b):
        return False
    if _seniority(a.title_normalized) != _seniority(b.title_normalized):
        return False
    if title_similarity(a.title_normalized, b.title_normalized) < TITLE_THRESHOLD:
        return False
    return description_similarity(a.description_text, b.description_text) >= DESCRIPTION_THRESHOLD


def choose_canonical(a: Job, b: Job) -> tuple[Job, Job]:
    """(canonical, duplicate): prefer ATS over aggregator, then the one seen first."""
    ra, rb = SOURCE_RANK.get(a.source, 0), SOURCE_RANK.get(b.source, 0)
    if ra != rb:
        return (a, b) if ra > rb else (b, a)
    fa, fb = a.first_seen_at, b.first_seen_at
    if fa and fb and fa != fb:
        return (a, b) if fa < fb else (b, a)
    return (a, b) if str(a.id) <= str(b.id) else (b, a)


async def apply_dedupe(repo: JobRepository, job: Job) -> str:
    """Dedupe one new or changed job. Returns 'repost', 'duplicate', 'canonical' or 'unique'."""
    same_fp = await repo.find_same_fingerprint(job.fingerprint, job.oid)
    same_source = [j for j in same_fp if j.source == job.source]
    if same_source:
        # Same posting re-listed under a new id: the new one wins, the old ones point to it.
        job.repost_count = max(j.repost_count for j in same_source) + 1
        await repo.set_fields(job.oid, repost_count=job.repost_count, duplicate_of=None)
        for old in same_source:
            await repo.set_fields(old.oid, duplicate_of=job.oid)
    others = [j for j in same_fp if j.source != job.source and j.duplicate_of is None]
    if not others:
        others = [
            j
            for j in await repo.find_same_company(job.company_normalized, job.oid)
            if j.source != job.source and is_duplicate(job, j)
        ]
    if not others:
        return "repost" if same_source else "unique"
    outcome = "canonical"
    canonical = job
    for other in others:
        winner, loser = choose_canonical(canonical, other)
        canonical = winner
        await repo.set_fields(loser.oid, duplicate_of=winner.oid)
        if loser.id == job.id:
            outcome = "duplicate"
    if outcome == "canonical":
        await repo.set_fields(job.oid, duplicate_of=None)
    return "repost" if same_source and outcome != "duplicate" else outcome
