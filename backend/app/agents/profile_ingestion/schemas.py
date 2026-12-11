"""Structured-output schemas for profile extraction (LLM boundary)."""

from typing import Literal

from pydantic import BaseModel, Field


class ParsedContact(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None


class ParsedExperience(BaseModel):
    company: str
    title: str
    start: str | None = Field(default=None, description="YYYY-MM")
    end: str | None = Field(default=None, description="YYYY-MM, null if current")
    location: str | None = None
    bullets: list[str] = Field(default_factory=list, description="verbatim from the document")
    skills: list[str] = Field(default_factory=list)


class ParsedEducation(BaseModel):
    institution: str
    degree: str | None = None
    start: str | None = None
    end: str | None = None


class ParsedCertification(BaseModel):
    name: str
    issuer: str | None = None
    date: str | None = None


class ParsedDocument(BaseModel):
    contact: ParsedContact = ParsedContact()
    headline: str | None = None
    summary: str | None = None
    experiences: list[ParsedExperience] = Field(default_factory=list)
    education: list[ParsedEducation] = Field(default_factory=list)
    certifications: list[ParsedCertification] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class SameRole(BaseModel):
    verdict: Literal["same", "different"]
