from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.base import MongoModel, PyObjectId

OnboardingStep = Literal["upload", "profile", "preferences", "done"]
AgentStatus = Literal["draft", "active", "paused"]


class AgentState(BaseModel):
    status: AgentStatus = "draft"
    paused_until: datetime | None = None
    activated_at: datetime | None = None


class User(MongoModel):
    email: str
    name: str | None = None
    email_verified_at: datetime | None = None
    last_sign_in_at: datetime | None = None
    timezone: str = "Asia/Kolkata"
    agent: AgentState = AgentState()
    plan: Literal["early_access"] = "early_access"
    onboarding_step: OnboardingStep = "upload"
    empty_streak: int = 0
    linkedin_url: str | None = None


class Session(MongoModel):
    user_id: PyObjectId
    token_hash: str
    expires_at: datetime
    user_agent: str | None = None


class LoginCode(MongoModel):
    email: str
    code_hash: str
    expires_at: datetime
    attempts: int = 0
    used_at: datetime | None = None
    requested_ip: str | None = None
