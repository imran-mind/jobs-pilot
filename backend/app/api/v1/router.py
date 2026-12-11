"""Mounts every v1 router. Feature routers are added here as stories land."""

from fastapi import APIRouter

from app.api.v1 import (
    agent,
    agent_runs,
    auth,
    documents,
    health,
    me,
    preferences,
    profile,
    tailored_resumes,
)
from app.config import Settings


def build_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    router.include_router(health.router)
    router.include_router(auth.router)
    router.include_router(me.router)
    router.include_router(agent_runs.router)
    router.include_router(documents.router)
    router.include_router(profile.router)
    router.include_router(preferences.router)
    router.include_router(agent.router)
    router.include_router(tailored_resumes.router)
    if settings.env == "test":
        from app.api.v1 import test_support

        router.include_router(test_support.router)
    return router
