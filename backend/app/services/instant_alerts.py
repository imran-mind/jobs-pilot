"""Instant alerts for very high matches (S70).

After each ingestion, opted-in active users get their new jobs scored straight away. A match at
or above their alert bar (default 90) is emailed on its own, at most `MAX_PER_DAY` per user per
local day. Sending claims the match as sent, so the digest never repeats it (rule 5 holds: the
alert bar is at least the digest bar).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import structlog
from bson import ObjectId

from app.agents.deps import Deps
from app.agents.matching.graph import run_matching
from app.auth.signing import LinkSigner
from app.db.repositories.jobs import JobRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.users import UserRepository
from app.models.match import Match
from app.models.preferences import Preferences
from app.services import digest_email

log = structlog.get_logger(__name__)

MAX_PER_DAY = 3


def day_start(now: datetime, timezone: str) -> datetime:
    local = now.astimezone(ZoneInfo(timezone))
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


def alert_bar(prefs: Preferences) -> int:
    """Never below the digest bar: an alert is a digest item sent early, not a looser one."""
    return max(prefs.alert_threshold, prefs.match_threshold)


def pick_alerts(matches: list[Match], bar: int, remaining: int) -> list[Match]:
    """Best first; only untouched matches that pass every hard filter and clear the bar."""
    ok = [
        m
        for m in matches
        if m.score >= bar
        and m.status == "new"
        and m.sent_in_digest_id is None
        and m.alerted_at is None
        and "fail" not in m.filters.values()
    ]
    ok.sort(key=lambda m: -m.score)
    return ok[: max(remaining, 0)]


async def alerts_for_user(
    deps: Deps, user_id: ObjectId, prefs: Preferences, job_ids: list[ObjectId]
) -> int:
    users = UserRepository(deps.db, deps.clock)
    user = await users.get(user_id)
    if user is None:
        return 0
    matches_repo = MatchRepository(deps.db, deps.clock)
    sent_today = await matches_repo.count_alerted_since(
        user_id, day_start(deps.clock.now(), user.timezone)
    )
    if sent_today >= MAX_PER_DAY:
        log.info("alerts.daily_cap", user_id=str(user_id))
        return 0
    result = await run_matching(deps, user_id, job_ids, paste=False)
    ids = [ObjectId(i) for i in (result.get("output_ref") or {}).get("match_ids", [])]
    picked = pick_alerts(
        await matches_repo.get_many(user_id, ids), alert_bar(prefs), MAX_PER_DAY - sent_today
    )
    if not picked:
        return 0
    jobs = {
        j.oid: j
        for j in await JobRepository(deps.db, deps.clock).get_many([m.job_id for m in picked])
    }
    links = digest_email.LinkBuilder(
        deps.settings.app_base_url, LinkSigner(deps.settings, deps.clock), user_id
    )
    sent = 0
    for match in picked:
        job = jobs.get(match.job_id)
        if job is None or not await matches_repo.claim_alert(user_id, match.oid):
            continue
        email = digest_email.render_alert(
            job=digest_email.digest_job(match, job, False, links),
            alert_threshold=alert_bar(prefs),
            links=links,
        )
        try:
            await deps.email.send(user.email, email.subject, email.html, email.text, email.headers)
        except Exception as exc:
            await matches_repo.release_alert(user_id, match.oid)  # the digest still gets it
            log.error("alerts.send_failed", user_id=str(user_id), error=str(exc)[:300])
            continue
        sent += 1
        log.info("alerts.sent", user_id=str(user_id), match_id=match.id_str, score=match.score)
    return sent


async def send_instant_alerts(deps: Deps, job_ids: list[ObjectId]) -> int:
    """Score `job_ids` (this ingestion's new jobs) for every opted-in active user and alert on
    the very best. Returns the number of alert emails sent."""
    if not job_ids:
        return 0
    users = [
        u
        for u in await UserRepository(deps.db, deps.clock).active_users()
        if u.agent.status == "active"
    ]
    if not users:
        return 0
    prefs = await PreferencesRepository(deps.db, deps.clock).for_users([u.oid for u in users])
    total = 0
    for p in prefs:
        if not p.instant_alerts_enabled:
            continue
        try:
            total += await alerts_for_user(deps, p.user_id, p, job_ids)
        except Exception as exc:  # one user's failure never stops the others
            log.error("alerts.user_failed", user_id=str(p.user_id), error=str(exc)[:300])
    return total
