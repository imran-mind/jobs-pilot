"""FastAPI app factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.agents.checkpointer import create_checkpointer
from app.agents.deps import Deps
from app.agents.runner import AgentRunner
from app.api.v1.router import build_router
from app.config import Settings, get_settings
from app.core.clock import Clock, SystemClock
from app.core.errors import install_error_handlers
from app.core.logging import RequestIdMiddleware, configure_logging
from app.core.origin import OriginCheckMiddleware
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.tracing import observability_callbacks
from app.db.client import create_client, database
from app.db.indexes import apply_indexes
from app.db.repositories.llm_usage import LlmUsageRepository
from app.email.base import EmailSender, get_email_sender
from app.llm.usage import UsageCallbackHandler
from app.services.scheduler import DigestScheduler, NoopScheduler
from app.worker.scheduling import DbDigestScheduler

log = structlog.get_logger(__name__)


def _operation_id(route: APIRoute) -> str:
    tag = str(route.tags[0]) if route.tags else "default"
    return f"{tag}_{route.name}"


def create_app(
    settings: Settings | None = None,
    *,
    connect_db: bool = True,
    clock: Clock | None = None,
    email: EmailSender | None = None,
    scheduler: DigestScheduler | None = None,
) -> FastAPI:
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
        checkpoint_client = None
        if connect_db:
            checkpointer = None
            try:
                checkpointer, checkpoint_client = create_checkpointer(settings)
            except Exception as exc:  # degraded mode: health reports db down
                log.error("db.checkpointer_failed", error=str(exc))
            deps = Deps(
                db=app.state.db, settings=settings, clock=app.state.clock, email=app.state.email
            )
            deps.callbacks.append(
                UsageCallbackHandler(LlmUsageRepository(app.state.db, app.state.clock), settings)
            )
            deps.callbacks.extend(observability_callbacks(settings))
            app.state.deps = deps
            if scheduler is None:
                app.state.scheduler = DbDigestScheduler(app.state.db, app.state.clock, settings)
            app.state.runner = AgentRunner(deps, checkpointer)
        yield
        if connect_db:
            await app.state.runner.shutdown()
        if checkpoint_client is not None:
            checkpoint_client.close()
        if client is not None:
            await client.close()

    app = FastAPI(
        title="JobPilot API",
        version=settings.version,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs" if not settings.is_production else None,
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    app.state.settings = settings
    app.state.db = None
    app.state.clock = clock or SystemClock()
    app.state.email = email or get_email_sender(settings)
    app.state.scheduler = scheduler or NoopScheduler()
    app.add_middleware(OriginCheckMiddleware, allowed_origin=settings.app_base_url)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.uses_https)
    install_error_handlers(app)
    app.include_router(build_router(settings))
    return app


def __getattr__(name: str) -> FastAPI:
    # `fastapi dev app/main.py` looks for a module-level `app`; build it lazily so that
    # importing this module in tests does not read the environment.
    if name == "app":
        return create_app()
    raise AttributeError(name)
