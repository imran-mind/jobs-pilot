"""Profile Context use cases: build, view, resolve conflicts, edit (each edit = new version)."""

from typing import Any

from bson import ObjectId
from langchain_core.embeddings import Embeddings

from app.agents.runner import AgentRunner
from app.core.clock import Clock
from app.core.errors import AppError, NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.db.repositories.documents import DocumentRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.agent_run import AgentRun
from app.models.profile import Bullet, Experience, Profile, ProfileContent, Skill
from app.models.user import User
from app.schemas.profile import ExperienceIn, ExperiencePatch, ProfileOut, ProfilePatch
from app.services import profile_merge
from app.services.skills import canonicalize, display_name, slug


class ProfileService:
    def __init__(
        self,
        *,
        profiles: ProfileRepository,
        documents: DocumentRepository,
        runs: AgentRunRepository,
        runner: AgentRunner,
        embeddings: Embeddings,
        clock: Clock,
    ) -> None:
        self.profiles = profiles
        self.documents = documents
        self.runs = runs
        self.runner = runner
        self.embeddings = embeddings
        self.clock = clock

    async def build(self, user: User) -> AgentRun:
        resume = await self.documents.active(user.oid, "resume")
        if resume is None:
            raise AppError("resume_required", "Upload your resume first", 409)
        linkedin = await self.documents.active(user.oid, "linkedin_pdf")
        for doc in (resume, linkedin):
            if doc:
                await self.documents.update(
                    user.oid, doc.oid, parse_status="pending", parse_error=None
                )
        return await self.runner.start_run(
            "profile_ingestion",
            {
                "user_id": user.id_str,
                "resume_doc_id": resume.id_str,
                "linkedin_doc_id": linkedin.id_str if linkedin else None,
                "linkedin_url": user.linkedin_url,
            },
            user.oid,
            input_ref={"resume": resume.id_str, "linkedin": linkedin.id_str if linkedin else None},
        )

    async def waiting_run(self, user_id: ObjectId) -> AgentRun | None:
        run = await self.runs.latest_for_user(user_id, "profile_ingestion")
        return run if run and run.status == "needs_input" else None

    async def view(self, user: User) -> ProfileOut:
        waiting = await self.waiting_run(user.oid)
        if waiting and waiting.needs_input and waiting.needs_input.get("draft"):
            draft = ProfileContent.model_validate(waiting.needs_input["draft"])
            current = await self.profiles.get_current(user.oid)
            return ProfileOut(
                **draft.model_dump(),
                version=current.version if current else 0,
                status="draft",
                pending_run_id=waiting.id_str,
            )
        profile = await self.profiles.get_current(user.oid)
        if profile is None:
            raise NotFoundError("profile")
        return to_out(profile)

    async def current(self, user_id: ObjectId) -> Profile:
        profile = await self.profiles.get_current(user_id)
        if profile is None:
            raise NotFoundError("profile")
        return profile

    async def resolve(
        self, user: User, resolutions: dict[str, str | None]
    ) -> tuple[str | None, int | None]:
        waiting = await self.waiting_run(user.oid)
        if waiting is not None:
            await self.runner.resume_run(waiting.oid, resolutions)
            return waiting.id_str, None
        profile = await self.current(user.oid)
        unknown = set(resolutions) - {c.id for c in profile.conflicts}
        if unknown:
            raise AppError("unknown_conflict", "That question was already answered", 409)
        content = profile_merge.apply_resolutions(_content(profile), resolutions)
        saved = await self._save(user.oid, content, "Resolved differences between your documents")
        return None, saved.version

    async def patch(self, user: User, body: ProfilePatch) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        fields = body.model_dump(exclude_unset=True)
        for key in ("headline", "summary", "seniority", "domains"):
            if key in fields:
                setattr(content, key, fields[key])
        if "name" in fields:
            content.contact.name = fields["name"]
        if "location" in fields:
            content.contact.location = fields["location"]
        changed = ", ".join(sorted(fields)) or "nothing"
        return to_out(await self._save(user.oid, content, f"Edited {changed}"))

    async def add_experience(self, user: User, body: ExperienceIn) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        exp_id = _next_id("exp", [e.id for e in content.experiences])
        content.experiences.insert(
            0,
            Experience(
                id=exp_id,
                company=body.company,
                title=body.title,
                start=body.start,
                end=body.end,
                location=body.location,
                bullets=[
                    Bullet(id=f"{exp_id}_b{i}", text=t, sources=["user"])
                    for i, t in enumerate(body.bullets, 1)
                ],
                skills=body.skills,
                sources=["user"],
            ),
        )
        content.experiences = _sort_experiences(content.experiences)
        return to_out(
            await self._save(
                user.oid, content, f"Added role: {body.title} at {body.company}", recompute=True
            )
        )

    async def edit_experience(self, user: User, exp_id: str, body: ExperiencePatch) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        exp = next((e for e in content.experiences if e.id == exp_id), None)
        if exp is None:
            raise NotFoundError("experience")
        fields = body.model_dump(exclude_unset=True)
        for key in ("company", "title", "start", "end", "location", "skills"):
            if key in fields:
                setattr(exp, key, fields[key])
        if exp.start and exp.end and exp.end < exp.start:
            raise AppError("validation_error", "end must be on or after start", 422)
        if "bullets" in fields:
            by_text = {b.text: b for b in exp.bullets}
            existing_ids = [b.id for b in exp.bullets]
            new: list[Bullet] = []
            for text in fields["bullets"]:
                if text in by_text:
                    new.append(by_text[text])
                else:
                    bid = _next_id(f"{exp.id}_b", existing_ids + [b.id for b in new], sep="")
                    new.append(Bullet(id=bid, text=text, sources=["user"]))
            exp.bullets = new
        content.experiences = _sort_experiences(content.experiences)
        return to_out(
            await self._save(
                user.oid, content, f"Edited role: {exp.title} at {exp.company}", recompute=True
            )
        )

    async def delete_experience(self, user: User, exp_id: str) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        exp = next((e for e in content.experiences if e.id == exp_id), None)
        if exp is None:
            raise NotFoundError("experience")
        content.experiences = [e for e in content.experiences if e.id != exp_id]
        content.conflicts = [c for c in content.conflicts if f".{exp_id}." not in c.field]
        return to_out(
            await self._save(
                user.oid, content, f"Removed role: {exp.title} at {exp.company}", recompute=True
            )
        )

    async def add_skill(self, user: User, name: str) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        canonical = canonicalize(name)
        if any(s.canonical == canonical for s in content.skills):
            raise AppError("skill_exists", "That skill is already on your profile", 409)
        content.skills.append(
            Skill(
                id=f"skill_{slug(canonical).replace('.', '_').replace('/', '_')}",
                name=display_name(name),
                canonical=canonical,
                user_added=True,
            )
        )
        return to_out(await self._save(user.oid, content, f"Added skill: {display_name(name)}"))

    async def edit_skill(self, user: User, skill_id: str, name: str) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        skill = next((s for s in content.skills if s.id == skill_id), None)
        if skill is None:
            raise NotFoundError("skill")
        skill.name = display_name(name)
        skill.canonical = canonicalize(name)
        skill.user_added = True
        return to_out(await self._save(user.oid, content, f"Edited skill: {skill.name}"))

    async def delete_skill(self, user: User, skill_id: str) -> ProfileOut:
        profile = await self.current(user.oid)
        content = _content(profile)
        skill = next((s for s in content.skills if s.id == skill_id), None)
        if skill is None:
            raise NotFoundError("skill")
        content.skills = [s for s in content.skills if s.id != skill_id]
        return to_out(await self._save(user.oid, content, f"Removed skill: {skill.name}"))

    async def versions(self, user: User) -> list[dict[str, Any]]:
        return await self.profiles.list_versions(user.oid)

    async def _save(
        self, user_id: ObjectId, content: ProfileContent, summary: str, *, recompute: bool = False
    ) -> Profile:
        if recompute:
            content = profile_merge.finalize(content, self.clock.now().date())
        embedding = await self.embeddings.aembed_query(profile_merge.embedding_text(content))
        return await self.profiles.save_new_version(user_id, content, summary, embedding)


def _content(profile: Profile) -> ProfileContent:
    return ProfileContent.model_validate(
        profile.model_dump(include=set(ProfileContent.model_fields))
    )


def to_out(profile: Profile) -> ProfileOut:
    return ProfileOut(
        **_content(profile).model_dump(),
        version=profile.version,
        status="draft" if profile.conflicts else "ready",
        updated_at=profile.updated_at,
    )


def _next_id(prefix: str, existing: list[str], sep: str = "_") -> str:
    numbers = []
    for e in existing:
        tail = e[len(prefix) + len(sep) :] if e.startswith(prefix + sep) else ""
        if tail.isdigit():
            numbers.append(int(tail))
    return f"{prefix}{sep}{max(numbers, default=0) + 1}"


def _sort_experiences(exps: list[Experience]) -> list[Experience]:
    return sorted(exps, key=lambda e: (e.end is None, e.end or "", e.start or ""), reverse=True)
