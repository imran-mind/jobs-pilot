"""Threshold preview: "Last week you'd have got ~N jobs a day" (vision §4.4).

Deterministic only (no LLM): the last 7 days of analysed jobs are hard-filtered and scored
with the same code as matching, then counted per threshold. Stored matches only hold jobs
above the user's current bar, so they can't estimate lower presets; this does. Cached for an
hour per (user, profile version, preferences).
"""

import hashlib
import json
import time
from datetime import timedelta

from bson import ObjectId

from app.config import Settings
from app.core.clock import Clock
from app.db.repositories.jobs import JobRepository
from app.models.preferences import PreferencesContent
from app.models.profile import Profile
from app.services import filters, scoring

PRESETS = (50, 60, 70, 75, 80, 90)
WINDOW_DAYS = 7
CACHE_TTL_SECONDS = 3600

_cache: dict[str, tuple[float, list[int]]] = {}


def clear_cache() -> None:
    _cache.clear()


def _key(
    user_id: ObjectId, profile: Profile, prefs: PreferencesContent, weights: scoring.Weights
) -> str:
    payload = {"prefs": prefs.model_dump(mode="json"), "weights": weights.__dict__}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode())
    return f"{user_id}:{profile.version}:{digest.hexdigest()[:16]}"


async def recent_scores(
    jobs: JobRepository,
    profile: Profile,
    prefs: PreferencesContent,
    settings: Settings,
    clock: Clock,
    weights: scoring.Weights | None = None,
) -> list[int]:
    """Scores with the user's learned weights when given (S66), else the defaults."""
    now = clock.now()
    weights = weights or scoring.Weights(
        skills=settings.match_weight_skills,
        seniority=settings.match_weight_seniority,
        domain=settings.match_weight_domain,
        semantic=settings.match_weight_semantic,
    )
    out: list[int] = []
    for job in await jobs.recent_analyzed(now - timedelta(days=WINDOW_DAYS)):
        if job.analysis is None or not filters.apply_all(job, prefs).passed:
            continue
        sim = (
            scoring.cosine(profile.embedding, job.embedding)
            if profile.embedding and job.embedding
            else None
        )
        base, _, _ = scoring.score_job(profile, job.analysis, sim, weights, now.date())
        out.append(
            scoring.finalize_score(
                base, 0, is_stale=job.quality.is_stale, stale_penalty=settings.match_stale_penalty
            )
        )
    return out


async def cached_scores(
    jobs: JobRepository,
    user_id: ObjectId,
    profile: Profile,
    prefs: PreferencesContent,
    settings: Settings,
    clock: Clock,
    weights: scoring.Weights | None = None,
) -> tuple[list[int], bool]:
    """Returns (scores, cache_hit)."""
    weights = weights or scoring.Weights(
        skills=settings.match_weight_skills,
        seniority=settings.match_weight_seniority,
        domain=settings.match_weight_domain,
        semantic=settings.match_weight_semantic,
    )
    key = _key(user_id, profile, prefs, weights)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1], True
    scores = await recent_scores(jobs, profile, prefs, settings, clock, weights)
    _cache[key] = (time.monotonic(), scores)
    return scores, False


def per_day(scores: list[int], threshold: int) -> float:
    return round(sum(1 for s in scores if s >= threshold) / WINDOW_DAYS, 1)
