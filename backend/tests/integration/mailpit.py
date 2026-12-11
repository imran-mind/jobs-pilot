"""Helpers to read captured email from Mailpit's HTTP API."""

import os
from typing import Any

import httpx

MAILPIT_URL = os.environ.get("MAILPIT_URL", "http://localhost:8025")


async def messages_to(address: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(base_url=MAILPIT_URL, timeout=5) as c:
        r = await c.get("/api/v1/search", params={"query": f"to:{address}"})
        r.raise_for_status()
        return list(r.json().get("messages", []))


async def message(message_id: str) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=MAILPIT_URL, timeout=5) as c:
        r = await c.get(f"/api/v1/message/{message_id}")
        r.raise_for_status()
        data: dict[str, Any] = r.json()
        return data


async def mailpit_available() -> bool:
    try:
        async with httpx.AsyncClient(base_url=MAILPIT_URL, timeout=2) as c:
            return (await c.get("/api/v1/info")).status_code == 200
    except httpx.HTTPError:
        return False
