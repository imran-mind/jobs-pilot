"""Keeps a user's learned scoring weights and exclusion suggestions up to date (S66).

`refresh` runs after every piece of feedback: it rebuilds the signals from the user's
feedback, matches and jobs, then saves the weights and any new suggestions.
"""

from typing import Any

from bson import ObjectId

from app.config import Settings
from app.core.clock import Clock
from app.core.errors import NotFoundError
from app.db.client import Db
from app.db.repositories.jobs import JobRepository
from app.db.repositories.learning import ScoringProfileRepository, SuggestionRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.preferences import PreferencesRepository
from app.models.learning import ScoringProfile, Suggestion
from app.models.preferences import PreferencesContent
from app.services import learning
from app.services.learning import FeedbackSignal, Verdict
from app.services.scoring import Weights


def default_weights(s: Settings) -> Weights:
    return Weights(
        skills=s.match_weight_skills,
        seniority=s.match_weight_seniority,
        domain=s.match_weight_domain,
        semantic=s.match_weight_semantic,
    )


async def weights_for(db: Db, clock: Clock, settings: Settings, user_id: ObjectId) -> Weights:
    """Learned weights when active, else the defaults. Used by matching and the preview."""
    profile = await ScoringProfileRepository(db, clock).get(user_id)
    if profile is None or not profile.active:
        return default_weights(settings)
    return Weights(**{c: profile.weights[c] for c in learning.COMPONENTS})


class LearningService:
    def __init__(self, db: Db, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings
        self.profiles = ScoringProfileRepository(db, clock)
        self.suggestions = SuggestionRepository(db, clock)
        self.prefs = PreferencesRepository(db, clock)

    async def signals(self, user_id: ObjectId) -> list[FeedbackSignal]:
        # Latest verdict per match wins (a 👍 later changed to 👎 counts as 👎).
        rows: list[dict[str, Any]] = (
            await self.db["feedback"]
            .find({"user_id": user_id, "kind": {"$in": ["good_fit", "applied", "not_for_me"]}})
            .sort("updated_at", 1)
            .to_list()
        )
        latest: dict[ObjectId, dict[str, Any]] = {r["match_id"]: r for r in rows}
        matches = {
            m.oid: m
            for m in await MatchRepository(self.db, self.clock).get_many(user_id, list(latest))
        }
        jobs = {
            j.oid: j
            for j in await JobRepository(self.db, self.clock).get_many(
                [m.job_id for m in matches.values()]
            )
        }
        out: list[FeedbackSignal] = []
        for match_id, fb in latest.items():
            match = matches.get(match_id)
            job = jobs.get(match.job_id) if match else None
            if match is None or job is None:
                continue
            verdict: Verdict = "disliked" if fb["kind"] == "not_for_me" else "liked"
            industry = job.company_info.industry or (
                job.analysis.domain[0] if job.analysis and job.analysis.domain else None
            )
            b = match.breakdown
            out.append(
                FeedbackSignal(
                    verdict=verdict,
                    reason=fb.get("reason"),
                    breakdown={
                        "skills": b.skills,
                        "seniority": b.seniority,
                        "domain": b.domain,
                        "semantic": b.semantic,
                    },
                    company=job.company,
                    industry=industry,
                )
            )
        return out

    async def refresh(self, user_id: ObjectId) -> ScoringProfile:
        signals = await self.signals(user_id)
        learned = learning.learn_weights(signals, default_weights(self.settings))
        profile = await self.profiles.save(
            ScoringProfile(
                user_id=user_id,
                weights=learning.as_dict(learned.weights),
                deltas=learned.deltas,
                explanations=learned.explanations,
                feedback_used=learned.used,
                active=learned.active,
            )
        )
        prefs = await self.prefs.get(user_id)
        content = PreferencesContent.model_validate(prefs.model_dump()) if prefs else None
        for d in learning.suggest_exclusions(
            signals,
            content.excluded_companies if content else [],
            content.excluded_industries if content else [],
        ):
            await self.suggestions.add_if_new(
                Suggestion(
                    user_id=user_id,
                    kind=d.kind,
                    value=d.value,
                    key=learning.normalize(d.value),
                    evidence=d.evidence,
                    message=d.message,
                )
            )
        return profile

    async def reset(self, user_id: ObjectId) -> None:
        """Forget learned weights (suggestions and feedback stay)."""
        await self.profiles.delete_for_user(user_id)

    async def decide(self, user_id: ObjectId, suggestion_id: ObjectId, accept: bool) -> Suggestion:
        s = await self.suggestions.get(user_id, suggestion_id)
        if s is None:
            raise NotFoundError("suggestion")
        if accept and s.status != "accepted":
            prefs = await self.prefs.get(user_id)
            content = (
                PreferencesContent.model_validate(prefs.model_dump())
                if prefs
                else PreferencesContent()
            )
            field = "excluded_companies" if s.kind == "exclude_company" else "excluded_industries"
            current: list[str] = getattr(content, field)
            if learning.normalize(s.value) not in {learning.normalize(v) for v in current}:
                setattr(content, field, [*current, s.value])
                await self.prefs.upsert(user_id, content)
        decided = await self.suggestions.decide(
            user_id, suggestion_id, "accepted" if accept else "dismissed"
        )
        assert decided is not None
        return decided
