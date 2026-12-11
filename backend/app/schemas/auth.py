from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.user import AgentStatus, OnboardingStep


class OtpRequestIn(BaseModel):
    email: EmailStr


class OtpVerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\s*\d{6}\s*$")


class SignInOut(BaseModel):
    next: str


class AgentOut(BaseModel):
    status: AgentStatus
    paused_until: datetime | None = None
    next_digest_at: datetime | None = None


class MeOut(BaseModel):
    id: str
    email: str
    name: str | None
    timezone: str
    onboarding_step: OnboardingStep
    agent: AgentOut
    plan: Literal["early_access"]


class MePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    timezone: str | None = None
    onboarding_step: Literal["upload", "profile", "preferences"] | None = None


class TestLoginIn(BaseModel):
    email: EmailStr
