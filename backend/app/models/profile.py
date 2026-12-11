"""Profile Context: the single source of truth about the user's experience (docs/data-model.md)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models.base import MongoModel, PyObjectId

Seniority = Literal[
    "intern", "junior", "mid", "senior", "staff", "principal", "manager", "director"
]
SourceKind = Literal["resume", "linkedin_pdf", "user"]


class Contact(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None


class Bullet(BaseModel):
    id: str
    text: str
    sources: list[SourceKind] = []


class Experience(BaseModel):
    id: str
    company: str
    title: str
    start: str | None = None  # YYYY-MM
    end: str | None = None  # YYYY-MM, None = current
    location: str | None = None
    bullets: list[Bullet] = []
    skills: list[str] = []
    sources: list[SourceKind] = []


class Education(BaseModel):
    id: str
    institution: str
    degree: str | None = None
    start: str | None = None
    end: str | None = None


class Certification(BaseModel):
    id: str
    name: str
    issuer: str | None = None
    date: str | None = None


class Skill(BaseModel):
    id: str
    name: str
    canonical: str
    years_used: float = 0.0
    last_used: str | None = None
    evidence: list[str] = []
    user_added: bool = False


class ConflictOption(BaseModel):
    value: str | None
    source: SourceKind


class Conflict(BaseModel):
    id: str
    field: str  # e.g. "experiences.exp_1.title"
    label: str = ""  # human text, e.g. "Your title at Flipkart"
    options: list[ConflictOption]
    resolved_value: str | None = None


class ProfileContent(BaseModel):
    """Everything in a profile version except storage metadata."""

    contact: Contact = Contact()
    headline: str | None = None
    summary: str | None = None
    seniority: Seniority | None = None
    years_experience: float = 0.0
    domains: list[str] = []
    experiences: list[Experience] = []
    education: list[Education] = []
    certifications: list[Certification] = []
    skills: list[Skill] = []
    conflicts: list[Conflict] = []


class Profile(MongoModel, ProfileContent):
    user_id: PyObjectId
    version: int = 0
    embedding: list[float] | None = Field(default=None, repr=False)
    change_summary: str | None = None

    def item_ids(self) -> set[str]:
        """Every id a tailored resume line may cite."""
        ids: set[str] = {"summary", "headline"}
        for e in self.experiences:
            ids.add(e.id)
            ids.update(b.id for b in e.bullets)
        ids.update(e.id for e in self.education)
        ids.update(c.id for c in self.certifications)
        ids.update(s.id for s in self.skills)
        return ids


class ProfileVersion(Profile):
    pass
