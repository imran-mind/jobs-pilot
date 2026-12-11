"""Mounts every v1 router. Feature routers are added here as stories land."""

from fastapi import APIRouter

from app.api.v1 import health
from app.config import Settings


def build_router(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    router.include_router(health.router)
    return router
