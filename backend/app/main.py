"""FastAPI app factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.api.v1.router import build_router
from app.config import Settings, get_settings
from app.core.errors import install_error_handlers
from app.core.logging import RequestIdMiddleware, configure_logging
from app.db.client import create_client, database
from app.db.indexes import apply_indexes

log = structlog.get_logger(__name__)


def _operation_id(route: APIRoute) -> str:
    tag = str(route.tags[0]) if route.tags else "default"
    return f"{tag}_{route.name}"


def create_app(settings: Settings | None = None, *, connect_db: bool = True) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        client = None
        if connect_db:
            client = create_client(settings)
            app.state.mongo = client
            app.state.db = database(client, settings.mongodb_db)
            try:
                await apply_indexes(app.state.db)
            except Exception as exc:
                log.error("db.startup_failed", error=str(exc))
        await _on_startup(app)
        yield
        await _on_shutdown(app)
        if client is not None:
            await client.close()

    app = FastAPI(
        title="JobPilot API",
        version=settings.version,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs" if not settings.is_production else None,
        redoc_url=None,
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    app.state.settings = settings
    app.state.db = None
    app.add_middleware(RequestIdMiddleware)
    install_error_handlers(app)
    app.include_router(build_router(settings))
    return app


async def _on_startup(app: FastAPI) -> None:
    """Hook for later stories (agent runner, etc.)."""


async def _on_shutdown(app: FastAPI) -> None:
    """Hook for later stories."""


def __getattr__(name: str) -> FastAPI:
    # `fastapi dev app/main.py` looks for a module-level `app`; build it lazily so that
    # importing this module in tests does not read the environment.
    if name == "app":
        return create_app()
    raise AttributeError(name)
