"""Job source connector interface and the shared HTTP client (docs/job-sources.md)."""

import asyncio
import random
import time
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

import httpx
import structlog

from app.models.job import NormalizedJob

log = structlog.get_logger(__name__)

USER_AGENT = "JobPilot/0.1 (+personal job-matching tool; public job APIs only)"
RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass
class RawJob:
    """A source payload, kept only for normalisation and debugging (never stored)."""

    source: str
    payload: dict[str, Any]
    context: dict[str, Any] = field(default_factory=dict)


class JobSource(Protocol):
    name: str

    def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]: ...

    def normalize(self, raw: RawJob) -> NormalizedJob: ...


class SourceError(Exception):
    """A source failed in a way worth recording (bad token, quota, repeated 5xx)."""


class RateLimiter:
    """Minimum interval between requests for one source (simple and good enough)."""

    def __init__(self, per_second: float) -> None:
        self.interval = 1.0 / per_second if per_second > 0 else 0.0
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        if not self.interval:
            return
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            if delay > 0:
                await asyncio.sleep(delay)
            self._next = max(now, self._next) + self.interval


def make_http_client(timeout: float = 20.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(timeout, connect=10.0),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
    )


class SourceHttp:
    """GET JSON with a per-source rate limit and retry/backoff on 429 and 5xx."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        per_second: float = 2.0,
        max_retries: int = 3,
        backoff_base: float = 0.5,
    ) -> None:
        self.client = client
        self.limiter = RateLimiter(per_second)
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.calls = 0

    async def get_json(self, url: str, params: Mapping[str, Any] | None = None) -> Any:
        attempt = 0
        while True:
            await self.limiter.wait()
            self.calls += 1
            try:
                resp = await self.client.get(url, params=params)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise SourceError(f"network error: {exc.__class__.__name__}") from exc
                await self._sleep(attempt, None)
                attempt += 1
                continue
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                await self._sleep(attempt, resp.headers.get("Retry-After"))
                attempt += 1
                continue
            if resp.status_code >= 400:
                raise SourceError(f"HTTP {resp.status_code} from {resp.url.host}")
            return resp.json()

    async def _sleep(self, attempt: int, retry_after: str | None) -> None:
        if retry_after and retry_after.isdigit():
            delay = min(float(retry_after), 30.0)
        else:
            delay = self.backoff_base * (2**attempt) + random.uniform(0, self.backoff_base / 2)
        log.info("source.retry", attempt=attempt + 1, delay=round(delay, 2))
        await asyncio.sleep(delay)
