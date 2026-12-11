"""Scheduler process. Job ingestion and per-user digests are registered here (S35, S48)."""

import asyncio
import signal

import structlog

from app.config import get_settings
from app.core.logging import configure_logging

log = structlog.get_logger(__name__)


async def run() -> None:
    settings = get_settings()
    configure_logging(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    log.info("worker.started", env=settings.env)
    await stop.wait()
    log.info("worker.stopped")
