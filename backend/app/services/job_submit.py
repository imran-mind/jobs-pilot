"""Score a job I found (S36): the user pastes a URL or the job description text.

For a URL we fetch the page once, because the user asked us to (10 s timeout, 2 MB cap,
public addresses only). LinkedIn URLs are never fetched (product rule 2): the user is asked
to paste the description instead. The text comes from the page's schema.org `JobPosting`
JSON-LD when present (most ATS pages have it), else from `<main>`/`<article>`/`<body>`.
"""

import asyncio
import hashlib
import ipaddress
import json
import re
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from bson import ObjectId
from pydantic import BaseModel, Field, HttpUrl, model_validator

from app.core.clock import Clock
from app.core.errors import AppError
from app.db.client import Db
from app.db.repositories.jobs import JobRepository
from app.models.job import Job, NormalizedJob
from app.sources.base import USER_AGENT
from app.sources.normalize import finalize, html_to_text, parse_datetime, parse_location

FETCH_TIMEOUT_S = 10.0
MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
MIN_DESCRIPTION_CHARS = 200
LINKEDIN = re.compile(r"(^|\.)linkedin\.(com|cn)$|^lnkd\.in$", re.I)


class SubmitJobIn(BaseModel):
    url: HttpUrl | None = None
    description_text: str | None = Field(default=None, max_length=50_000)
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _url_or_text(self) -> "SubmitJobIn":
        if self.url is None and not (self.description_text or "").strip():
            raise ValueError("Paste a job link or the job description")
        return self


def is_linkedin(url: str) -> bool:
    return bool(LINKEDIN.search(urlsplit(url).hostname or ""))


class PasteDescriptionRequired(AppError):
    def __init__(self, reason: str) -> None:
        super().__init__(
            "paste_description_required",
            reason,
            422,
            details={"field": "description_text"},
        )


# ---------------------------------------------------------------- fetching


async def _resolve(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None)
    return [str(i[4][0]) for i in infos]


async def ensure_public_host(host: str) -> None:
    """Refuse loopback, private, link-local (cloud metadata) and other non-public targets."""
    try:
        addresses = [host] if _is_ip(host) else await _resolve(host)
    except OSError as exc:
        raise PasteDescriptionRequired("We couldn't reach that link.") from exc
    for addr in addresses:
        if not ipaddress.ip_address(addr.split("%")[0]).is_global:
            raise PasteDescriptionRequired("We can't open that link.")


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return False
    return True


async def fetch_page(url: str, client: httpx.AsyncClient) -> tuple[str, str]:
    """GET a public HTML page once; returns (final_url, html). Redirects are checked too."""
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(current)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise PasteDescriptionRequired("We can't open that link.")
        if is_linkedin(current):
            raise PasteDescriptionRequired(
                "We don't open LinkedIn pages. Paste the job description instead."
            )
        await ensure_public_host(parts.hostname)
        try:
            async with client.stream(
                "GET",
                current,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.5"},
                follow_redirects=False,
                timeout=FETCH_TIMEOUT_S,
            ) as resp:
                if resp.is_redirect and "location" in resp.headers:
                    current = urljoin(current, resp.headers["location"])
                    continue
                if resp.status_code >= 400:
                    raise PasteDescriptionRequired(
                        "That page didn't load for us. Paste the job description instead."
                    )
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_PAGE_BYTES:
                        raise PasteDescriptionRequired(
                            "That page is too large. Paste the job description instead."
                        )
                encoding = resp.encoding or "utf-8"
                return current, body.decode(encoding, errors="replace")
        except httpx.HTTPError as exc:
            raise PasteDescriptionRequired(
                "That page didn't load for us. Paste the job description instead."
            ) from exc
    raise PasteDescriptionRequired("That link redirects too many times.")


# ---------------------------------------------------------------- extraction


@dataclass
class Extracted:
    title: str | None = None
    company: str | None = None
    description_text: str = ""
    location: str | None = None
    posted_at: datetime | None = None


class _PageParser(HTMLParser):
    """Collects JSON-LD blocks, <title>, og: meta, and the HTML of main/article/body."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.json_ld: list[str] = []
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in: str | None = None
        self._buf: list[str] = []
        self.sections: dict[str, list[str]] = {"main": [], "article": [], "body": []}
        self._depth: dict[str, int] = {"main": 0, "article": 0, "body": 0}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in, self._buf = "ld", []
        elif tag == "title":
            self._in, self._buf = "title", []
        elif tag == "meta":
            key = a.get("property") or a.get("name")
            if key and "content" in a:
                self.meta[key.lower()] = a["content"]
        if tag in self._depth:
            self._depth[tag] += 1
        self._emit(self.get_starttag_text() or "")

    def handle_endtag(self, tag: str) -> None:
        if self._in == "ld" and tag == "script":
            self.json_ld.append("".join(self._buf))
            self._in = None
        elif self._in == "title" and tag == "title":
            self.title = "".join(self._buf).strip()
            self._in = None
        self._emit(f"</{tag}>")
        if tag in self._depth:
            self._depth[tag] = max(0, self._depth[tag] - 1)

    def handle_data(self, data: str) -> None:
        if self._in:
            self._buf.append(data)
            return
        self._emit(data.replace("<", "&lt;"))

    def _emit(self, text: str) -> None:
        for name, depth in self._depth.items():
            if depth:
                self.sections[name].append(text)


def _job_posting(blocks: list[str]) -> dict[str, Any] | None:
    def walk(node: Any) -> dict[str, Any] | None:
        if isinstance(node, list):
            for n in node:
                if found := walk(n):
                    return found
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "JobPosting" in kinds:
                return node
            if "@graph" in node:
                return walk(node["@graph"])
        return None

    for raw in blocks:
        try:
            found = walk(json.loads(raw.strip()))
        except ValueError:
            continue
        if found:
            return found
    return None


def _ld_location(posting: dict[str, Any]) -> str | None:
    loc = posting.get("jobLocation")
    loc = loc[0] if isinstance(loc, list) and loc else loc
    if isinstance(loc, dict):
        addr = loc.get("address")
        if isinstance(addr, dict):
            parts = [addr.get(k) for k in ("addressLocality", "addressRegion", "addressCountry")]
            text = ", ".join(str(p) for p in parts if isinstance(p, str) and p)
            if text:
                return text
    if posting.get("jobLocationType") == "TELECOMMUTE":
        return "Remote"
    return None


def extract_posting(html: str) -> Extracted:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    posting = _job_posting(parser.json_ld)
    if posting:
        org = posting.get("hiringOrganization")
        company = org.get("name") if isinstance(org, dict) else org
        return Extracted(
            title=str(posting.get("title") or "").strip() or None,
            company=str(company).strip() if company else None,
            description_text=html_to_text(str(posting.get("description") or "")),
            location=_ld_location(posting),
            posted_at=parse_datetime(posting.get("datePosted")),
        )
    for name in ("main", "article", "body"):
        text = html_to_text("".join(parser.sections[name]))
        if len(text) >= MIN_DESCRIPTION_CHARS:
            break
    return Extracted(
        title=(parser.meta.get("og:title") or parser.title or "").strip() or None,
        company=(parser.meta.get("og:site_name") or "").strip() or None,
        description_text=text,
    )


# ---------------------------------------------------------------- job creation


def _first_line(text: str) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip().lstrip("•").strip()[:120]
    return "Pasted job"


async def create_submitted_job(
    db: Db,
    clock: Clock,
    user_id: ObjectId,
    data: SubmitJobIn,
    client: httpx.AsyncClient,
) -> Job:
    url = str(data.url) if data.url else None
    pasted = (data.description_text or "").strip()
    found = Extracted()
    if url and is_linkedin(url) and not pasted:
        # Never fetch LinkedIn: ask for the description text instead.
        raise PasteDescriptionRequired(
            "We don't open LinkedIn pages. Paste the job description instead."
        )
    if url and not pasted:
        url, html = await fetch_page(url, client)
        found = extract_posting(html)
        if len(found.description_text) < MIN_DESCRIPTION_CHARS:
            raise PasteDescriptionRequired(
                "We couldn't find the job description on that page. Paste it instead."
            )
    text = pasted or found.description_text
    title = (data.title or found.title or _first_line(text)).strip()
    company = (data.company or found.company or "").strip() or (
        urlsplit(url).hostname or "Unknown company" if url else "Unknown company"
    )
    key = hashlib.sha256(f"{user_id}|{url or ''}|{text}".encode()).hexdigest()[:24]
    job = finalize(
        NormalizedJob(
            source="user_submitted",
            source_job_id=f"{user_id}:{key}",
            url=url or "",
            apply_url=url or "",
            title=title,
            title_normalized="",
            company=company,
            company_normalized="",
            locations=[parse_location(found.location)] if found.location else [],
            description_text=text,
            posted_at=found.posted_at,
        )
    )
    repo = JobRepository(db, clock)
    saved, _ = await repo.upsert_from_source(job)
    await repo.set_fields(saved.oid, submitted_by=user_id)
    saved.submitted_by = user_id
    return saved
