# Job sources

Rule: **official APIs and public ATS boards only. Never scrape LinkedIn. Never log in as the user.** Respect each source's terms and rate limits. Verify current terms and API shapes before implementing a connector (they change).

Markets from day one: India, remote-global, US/EU (decision 1 in the vision doc).

## Connector interface

`backend/app/sources/base.py`:

```python
class JobSource(Protocol):
    name: str                                   # "adzuna", "greenhouse", ...
    async def fetch(self, since: datetime | None) -> AsyncIterator[RawJob]: ...
    def normalize(self, raw: RawJob) -> NormalizedJob: ...
```

- `RawJob` keeps the source payload (`dict`) for debugging; it is not stored long-term.
- `NormalizedJob` maps to the `jobs` collection fields (`docs/data-model.md`).
- Connectors use a shared `httpx.AsyncClient` with timeouts, retries with backoff on 429/5xx, and a per-source rate limiter.
- Tests use `respx` with recorded fixture payloads in `tests/fixtures/sources/<source>/`. No live calls in CI.

## Sources (MVP)

| Source | Type | Coverage | Notes |
|---|---|---|---|
| Adzuna | Aggregator REST API (app id + key) | India (`in`), US, UK, DE, FR, NL and more | Query per user target titles × countries, de-duplicated across users. Paginate; respect daily quota. Salary often present. |
| Greenhouse | Public Job Board API (`boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`) | Any company on Greenhouse | No key needed. Poll boards from `company_boards`. |
| Lever | Public Postings API (`api.lever.co/v0/postings/{company}?mode=json`) | Companies on Lever | No key needed. |
| Ashby | Public Job Posting API (`api.ashbyhq.com/posting-api/job-board/{name}`) | Companies on Ashby | No key needed. |
| User-submitted | Paste a URL or JD text | Anything the user finds | For a URL we fetch the page once (user-initiated), extract text; for LinkedIn URLs we do **not** fetch, we ask the user to paste the JD text. |

Later candidates (not MVP): JSearch (RapidAPI), Jooble, Careerjet, official partner programs (LinkedIn, Indeed, Naukri) if a partnership happens.

## Configuration

- `JOB_SOURCES`: comma list of `adzuna,greenhouse,lever,ashby` (default) or `fixtures` (tests and e2e: `tests/fixtures/sources/fixture_jobs.json`, fictional companies, posting dates relative to the clock).
- Adzuna needs `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`; without them the source is skipped and the run notes it. `ADZUNA_COUNTRIES` (default `in,us,gb,de,nl`) and `ADZUNA_DAILY_BUDGET` (calls per run, default 200).
- `INGEST_INTERVAL_MINUTES` (default 120), `INGEST_ON_START` (run once 5 s after the worker starts), `ANALYSIS_CONCURRENCY` (default 5).
- Manual run: `uv run python -m app.cli run-ingest [--source fixtures]`. The worker and the CLI share a Mongo lease, so they never run ingestion twice at once.

## Company board seed list

`backend/app/sources/seed_boards.yaml` holds an initial list of tech companies with Greenhouse/Lever/Ashby boards across India, US/EU and remote-first companies. `python -m app.cli boards import` loads the list (also done by `seed dev`); `boards add <provider> <token> --company <name>` adds one; `boards disable`, `boards list`; `boards check` calls every enabled board once and records `last_error` for broken ones (a broken board never fails an ingestion run). Tokens in the seed list come from each company's public board URL and must be re-checked with `boards check` from a machine that can reach the ATS hosts.

## Ingestion pipeline

`app/worker/jobs/ingest.py`, every 2 h:

1. For each enabled source and board: fetch since `last_polled_at` (or full for boards, they are small).
2. Normalize → compute `content_hash`, `fingerprint`.
3. Upsert by `(source, source_job_id)`; update `last_seen_at`.
4. **Dedupe** across sources: same `fingerprint`, or same company + title similarity ≥ 0.9 + description similarity ≥ 0.85 → mark newer as `duplicate_of` canonical (prefer ATS source over aggregator, since it has the direct apply link).
5. **Quality flags**: `is_stale` if `posted_at` older than 30 days or `repost_count ≥ 3`; `is_suspected_scam` if no company, asks for payment, or contact only via personal email/WhatsApp (heuristics + keyword list).
6. Mark jobs not seen for 7 days as `closed`.
7. Run job analysis + embedding for new/changed jobs (`docs/agents.md` §4).
8. Record an `agent_runs` row with counts per source (fetched, new, updated, duplicates, analyzed, errors).
