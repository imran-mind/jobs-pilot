import asyncio

import pytest

from app.worker.health import start_health_server

pytestmark = pytest.mark.unit


async def get(port: int, path: str) -> tuple[int, bytes]:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    await writer.drain()
    raw = await reader.read()
    writer.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    return int(head.split()[1]), body


async def test_healthz_reports_state_and_404s_elsewhere() -> None:
    state = {"ok": True}
    server = await start_health_server(0, lambda: state["ok"], host="127.0.0.1")
    port = server.sockets[0].getsockname()[1]
    try:
        assert await get(port, "/healthz") == (200, b'{"status": "ok"}')
        assert (await get(port, "/healthz?probe=1"))[0] == 200
        assert (await get(port, "/"))[0] == 404
        state["ok"] = False
        assert await get(port, "/healthz") == (503, b'{"status": "stopping"}')
    finally:
        server.close()
        await server.wait_closed()
