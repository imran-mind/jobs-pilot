"""On-demand tailored resumes for one match: start, view, download (docs/api.md).

Generation is idempotent: a ready resume for the current profile version is returned as is,
and a run in progress is not started twice. A failed run, or a resume built from an older
profile version, starts a new run.
"""

from dataclasses import dataclass
from typing import Literal

from bson import ObjectId

from app.agents.runner import AgentRunner
from app.core.errors import AppError, NotFoundError
from app.db.files import FileStore
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.matches import MatchRepository
from app.db.repositories.profiles import ProfileRepository
from app.db.repositories.tailored_resumes import TailoredResumeRepository
from app.models.tailored_resume import TailoredResumeDoc

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@dataclass
class TailoredResumeService:
    matches: MatchRepository
    profiles: ProfileRepository
    resumes: TailoredResumeRepository
    runs: AgentRunRepository
    runner: AgentRunner
    files: FileStore

    async def _match(self, user_id: ObjectId, match_id: ObjectId) -> ObjectId:
        match = await self.matches.get(user_id, match_id)
        if match is None:
            raise NotFoundError("match")
        return match.job_id

    async def _settle(self, doc: TailoredResumeDoc) -> TailoredResumeDoc:
        """A pending row whose run died is reported as failed."""
        if doc.status != "pending" or doc.run_id is None:
            return doc
        run = await self.runs.get(doc.run_id)
        if run is None or run.status != "failed":
            return doc
        updated = await self.resumes.set_fields(
            doc.user_id, doc.match_id, status="failed", error=run.error or "Generation failed"
        )
        return updated or doc

    async def _start(self, user_id: ObjectId, match_id: ObjectId) -> TailoredResumeDoc:
        run = await self.runner.start_run(
            "tailoring",
            {"user_id": str(user_id), "match_id": str(match_id)},
            user_id,
            input_ref={"match_id": match_id},
        )
        doc = await self.resumes.restart(user_id, match_id, run_id=run.oid)
        assert doc is not None
        return doc

    async def request(
        self, user_id: ObjectId, match_id: ObjectId
    ) -> tuple[TailoredResumeDoc, bool]:
        """Returns (row, started_new_run)."""
        job_id = await self._match(user_id, match_id)
        profile = await self.profiles.get_current(user_id)
        if profile is None:
            raise AppError("profile_required", "Build your profile first", 409)
        doc, created = await self.resumes.claim(
            TailoredResumeDoc(
                user_id=user_id, match_id=match_id, job_id=job_id, profile_version=profile.version
            )
        )
        if not created:
            doc = await self._settle(doc)
            current = doc.profile_version == profile.version
            if doc.status in ("ready", "fallback") and current:
                return doc, False
            if doc.status == "pending" and doc.run_id is not None:
                return doc, False
        return await self._start(user_id, match_id), True

    async def view(self, user_id: ObjectId, match_id: ObjectId) -> TailoredResumeDoc:
        await self._match(user_id, match_id)
        doc = await self.resumes.get_for_match(user_id, match_id)
        if doc is None:
            raise NotFoundError("tailored resume")
        return await self._settle(doc)

    async def file(
        self, user_id: ObjectId, match_id: ObjectId, fmt: Literal["pdf", "docx"]
    ) -> tuple[bytes, str, str]:
        """(bytes, media type, download filename)."""
        doc = await self.view(user_id, match_id)
        file_id = doc.files.pdf_gridfs_id if fmt == "pdf" else doc.files.docx_gridfs_id
        if doc.status not in ("ready", "fallback") or file_id is None:
            raise AppError("resume_not_ready", "The tailored resume isn't ready yet", 409)
        data = await self.files.get(file_id)
        return data, MEDIA_TYPES[fmt], f"resume-{match_id}.{fmt}"
