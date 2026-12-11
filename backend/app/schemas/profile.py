from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.models.document import DocumentKind, ParseStatus, ParseSummary
from app.models.profile import ProfileContent, Seniority

YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
BulletText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class DocumentOut(BaseModel):
    id: str
    kind: DocumentKind
    filename: str
    size_bytes: int
    parse_status: ParseStatus
    parse_error: str | None = None
    parse_summary: ParseSummary | None = None
    updated_at: datetime | None = None


class LinkedinUrlIn(BaseModel):
    url: str = Field(max_length=300)


class LinkedinUrlOut(BaseModel):
    url: str


class ProfileOut(ProfileContent):
    version: int
    status: str = Field(description="'ready', or 'draft' while conflicts wait for you")
    pending_run_id: str | None = None
    updated_at: datetime | None = None


class ProfilePatch(BaseModel):
    headline: Annotated[str, StringConstraints(max_length=200)] | None = None
    summary: Annotated[str, StringConstraints(max_length=2000)] | None = None
    seniority: Seniority | None = None
    domains: list[Annotated[str, StringConstraints(max_length=60)]] | None = Field(
        default=None, max_length=10
    )
    name: Annotated[str, StringConstraints(max_length=120)] | None = None
    location: Annotated[str, StringConstraints(max_length=120)] | None = None


class _DatesMixin(BaseModel):
    start: YearMonth | None = None
    end: YearMonth | None = None

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.start and self.end and self.end < self.start:
            raise ValueError("end must be on or after start")
        return self


class ExperienceIn(_DatesMixin):
    company: ShortText
    title: ShortText
    location: Annotated[str, StringConstraints(max_length=120)] | None = None
    bullets: list[BulletText] = Field(default_factory=list, max_length=20)
    skills: list[Annotated[str, StringConstraints(max_length=60)]] = Field(
        default_factory=list, max_length=40
    )


class ExperiencePatch(_DatesMixin):
    company: ShortText | None = None
    title: ShortText | None = None
    location: Annotated[str, StringConstraints(max_length=120)] | None = None
    bullets: list[BulletText] | None = Field(default=None, max_length=20)
    skills: list[Annotated[str, StringConstraints(max_length=60)]] | None = Field(
        default=None, max_length=40
    )


class SkillIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class Resolution(BaseModel):
    conflict_id: str
    value: str | None


class ResolveIn(BaseModel):
    resolutions: list[Resolution] = Field(min_length=1)


class ResolveOut(BaseModel):
    run_id: str | None = None
    version: int | None = None


class ProfileVersionOut(BaseModel):
    version: int
    created_at: datetime
    change_summary: str | None = None
