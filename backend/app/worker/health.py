"""Tiny HTTP health endpoint for the worker (Cloud Run probes `/healthz` on $PORT).

Plain asyncio, no web framework: one GET route, everything else is 404.
"""

import asyncio
import json
from collections.abc import Callable

import structlog

log = structlog.get_logger()


async def _handle(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, healthy: Callable[[], bool]
) -> None:
    try:
        async with asyncio.timeout(5):
            request_line = await reader.readline()
            while await reader.readline() not in (b"\r\n", b"\n", b""):
                pass
        parts = request_line.decode("latin-1").split()
        path = parts[1] if len(parts) >= 2 else ""
        if path.split("?")[0] == "/healthz":
            ok = healthy()
            status, body = (
                ("200 OK", {"status": "ok"})
                if ok
                else ("503 Service Unavailable", {"status": "stopping"})
            )
        else:
            status, body = "404 Not Found", {"status": "not_found"}
        payload = json.dumps(body).encode()
        writer.write(
            f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
            + payload
        )
        await writer.drain()
    except (TimeoutError, ConnectionError):
        pass
    finally:
        writer.close()


async def start_health_server(
    port: int,
    healthy: Callable[[], bool],
    host: str = "0.0.0.0",  # all interfaces: Cloud Run probes the container port
) -> asyncio.Server:
    server = await asyncio.start_server(lambda r, w: _handle(r, w, healthy), host, port)
    log.info("worker.health_listening", port=port)
    return server
