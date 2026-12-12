"""On-demand outreach drafts for one match (S68). Mirrors tailored resumes: idempotent per
profile version, a failed or outdated draft starts a new run."""

from dataclasses import dataclass

from bson import ObjectId

from app.agents.runner import AgentRunner
from app.core.errors import AppError, NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.outreach import OutreachRepository
from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.outreach import OutreachDraftDoc


@dataclass
class OutreachService:
    matches: MatchRepository
    profiles: ProfileRepository
    prefs: PreferencesRepository
    drafts: OutreachRepository
    runs: AgentRunRepository
    runner: AgentRunner

    async def _job_id(self, user_id: ObjectId, match_id: ObjectId) -> ObjectId:
        match = await self.matches.get(user_id, match_id)
        if match is None:
            raise NotFoundError("match")
        return match.job_id

    async def _settle(self, doc: OutreachDraftDoc) -> OutreachDraftDoc:
        if doc.status != "pending" or doc.run_id is None:
            return doc
        run = await self.runs.get(doc.run_id)
        if run is None or run.status != "failed":
            return doc
        updated = await self.drafts.set_fields(
            doc.user_id, doc.match_id, status="failed", error=run.error or "Drafting failed"
        )
        return updated or doc

    async def request(self, user_id: ObjectId, match_id: ObjectId) -> tuple[OutreachDraftDoc, bool]:
        job_id = await self._job_id(user_id, match_id)
        prefs = await self.prefs.get(user_id)
        if prefs is None or not prefs.outreach_drafts_enabled:
            raise AppError(
                "outreach_disabled", "Turn on cover letter drafts in your preferences first", 409
            )
        profile = await self.profiles.get_current(user_id)
        if profile is None:
            raise AppError("profile_required", "Build your profile first", 409)
        doc, created = await self.drafts.claim(
            OutreachDraftDoc(
                user_id=user_id, match_id=match_id, job_id=job_id, profile_version=profile.version
            )
        )
        if not created:
            doc = await self._settle(doc)
            if doc.status == "ready" and doc.profile_version == profile.version:
                return doc, False
            if doc.status == "pending" and doc.run_id is not None:
                return doc, False
        # Pending first, then start: a fast run can't be overwritten back to pending.
        await self.drafts.set_fields(
            user_id, match_id, status="pending", error=None, profile_version=profile.version
        )
        run = await self.runner.start_run(
            "outreach",
            {"user_id": str(user_id), "match_id": str(match_id)},
            user_id,
            input_ref={"match_id": match_id},
        )
        started = await self.drafts.set_fields(user_id, match_id, run_id=run.oid)
        assert started is not None
        return started, True

    async def view(self, user_id: ObjectId, match_id: ObjectId) -> OutreachDraftDoc:
        await self._job_id(user_id, match_id)
        doc = await self.drafts.get_for_match(user_id, match_id)
        if doc is None:
            raise NotFoundError("outreach_draft")
        return await self._settle(doc)
