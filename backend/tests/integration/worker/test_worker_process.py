"""The real worker process: serves /healthz on $PORT and exits cleanly on SIGTERM within 10 s."""

import asyncio
import os
import signal
import socket
import sys
import time
from pathlib import Path

import httpx
import pytest

from app.config import Settings

pytestmark = pytest.mark.integration
BACKEND = Path(__file__).resolve().parents[3]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def test_worker_health_and_graceful_sigterm(test_settings: Settings) -> None:
    port = free_port()
    env = os.environ | {
        "MONGODB_URI": test_settings.mongodb_uri,
        "MONGODB_DB": test_settings.mongodb_db,
        "PORT": str(port),
        "FAKE_LLM": "1",
        "INGEST_ON_START": "false",
        "ENV": "test",
    }
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.worker",
        cwd=BACKEND,
        env=env,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 30
        status = None
        async with httpx.AsyncClient() as client:
            while time.monotonic() < deadline:
                try:
                    status = (await client.get(f"http://127.0.0.1:{port}/healthz")).status_code
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.3)
        assert status == 200

        started = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        await asyncio.wait_for(proc.wait(), 10)
        assert time.monotonic() - started < 10
        assert proc.returncode == 0
        assert proc.stderr is not None
        assert b"worker.stopped" in await proc.stderr.read()
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
