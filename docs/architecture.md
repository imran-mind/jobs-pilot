# Architecture

Status: v1 (11 Dec 2026). Owner: Imran. Matches product vision v0.2.

## 1. System overview

```
                      ┌──────────────────────────── backend (Python) ─────────────────────────────┐
 Browser              │                                                                            │
 ┌──────────────┐     │  ┌──────────────┐        ┌──────────────────────────────┐                  │
 │ Next.js app  │──/api/*─▶ FastAPI (api) │──────▶ Services (domain logic)      │                  │
 │ (frontend/)  │◀─────│  │ app/api/     │        │ app/services/                │                  │
 └──────────────┘ JSON│  └──────┬───────┘        └──────┬───────────────┬───────┘                  │
        ▲             │         │ starts runs           │               │                          │
        │             │         ▼                       ▼               ▼                          │
        │             │  ┌──────────────┐        ┌─────────────┐  ┌────────────┐                   │
        │             │  │ LangGraph    │◀──────▶│ Repositories│  │ LLM layer  │──▶ Anthropic API  │
        │             │  │ graphs       │        │ app/db/     │  │ app/llm/   │──▶ Embeddings API │
        │             │  │ app/agents/  │        └──────┬──────┘  └────────────┘                   │
        │             │  └──────▲───────┘               │                                          │
        │             │         │ scheduled             ▼                                          │
        │             │  ┌──────┴───────┐        ┌─────────────┐   ┌──────────────┐                │
        │             │  │ Worker       │        │  MongoDB    │   │ Job sources  │ Adzuna, Greenhouse,
        │             │  │ app/worker/  │───────▶│ + GridFS    │   │ app/sources/ │ Lever, Ashby APIs
        │             │  │ (APScheduler)│        │ + Vector idx│   └──────────────┘                │
        │             │  └──────┬───────┘        └─────────────┘                                   │
        │             └─────────┼──────────────────────────────────────────────────────────────────┘
        │                       ▼
   user clicks          Email provider (Mailpit locally, Resend in prod) ──▶ user's inbox
   links in email
```

Two backend processes share one codebase:

- **api**: FastAPI. Serves the web app, handles uploads, triggers on-demand agent runs (profile ingestion, tailoring on click, score a pasted job).
- **worker**: APScheduler loop. Runs the shared job ingestion on a cadence, each user's digest before their delivery time, instant alerts for very high matches right after each ingestion (S70), and an hourly `insights_tick` that computes each active user's weekly skill-gap insight once per local week (S69).

The frontend never talks to MongoDB or LLMs. It only calls the backend `/api/v1/*` through a Next.js rewrite (same origin, so the session cookie just works).

## 2. Main flows

### 2.1 Onboarding (profile ingestion)
1. User uploads resume (PDF/DOCX) and optionally LinkedIn PDF → stored in GridFS, `documents` row created.
2. API starts the **profile ingestion graph** (`docs/agents.md` §3) as a background task; frontend polls `GET /api/v1/agent-runs/{id}`.
3. Graph extracts text, extracts structure with an LLM, merges sources, detects conflicts. If there are conflicts it **interrupts** and the run waits in `needs_input`.
4. User resolves conflicts on the Review screen → API resumes the graph → a new **Profile Context version** is saved.
5. User sets preferences → `Start my agent` sets `agent.status = active` and schedules the digest.

### 2.2 Job ingestion (shared pool, not per user)
Worker, every 2 hours (configurable): for each enabled source → fetch → normalize → dedupe → quality flags → JD analysis (LLM, cached by content hash) → embed → upsert into `jobs`. Fetch once, score per user.

### 2.3 Daily digest (per user)
Worker schedules each active user at `delivery_time - lead_time` (default 45 min) in their timezone. The **digest graph** runs: matching graph → tailor top K (if toggle on) → compose email → send → persist `digests` + mark jobs as sent. Idempotent per `(user_id, digest_date)`.

### 2.4 Feedback
Email buttons are signed links (`/api/v1/feedback/email?token=…`) that record 👍 / 👎 / Applied without login and redirect to a thank-you page. Web app uses the authenticated feedback endpoint.

## 3. Backend module layout

```
backend/
├── app/
│   ├── main.py              # FastAPI app factory
│   ├── config.py            # pydantic-settings Settings
│   ├── api/v1/              # routers only: parse request, call a service, return schema
│   ├── schemas/             # Pydantic request/response models (API contract)
│   ├── models/              # Pydantic domain models persisted in Mongo
│   ├── db/                  # client, indexes, repositories (one per collection)
│   ├── services/            # domain logic; no FastAPI imports
│   ├── agents/              # LangGraph graphs: one package per graph
│   │   ├── profile_ingestion/
│   │   ├── job_analysis/
│   │   ├── matching/
│   │   ├── tailoring/
│   │   └── digest/
│   ├── llm/                 # model factory, fake models, usage tracking, PII scrubbing, prompts loader
│   ├── sources/             # job source connectors (one module per source)
│   ├── parsing/             # PDF/DOCX text extraction
│   ├── rendering/           # resume DOCX/PDF + email templates
│   ├── email/               # EmailSender interface + Mailpit/Resend impls
│   ├── auth/                # sessions, email one-time codes (OTP), signed links
│   └── worker/              # scheduler entrypoint and job definitions
├── prompts/                 # versioned prompt templates (.md / .jinja)
├── tests/{unit,integration,fixtures,evals}
└── pyproject.toml
```

Dependency direction: `api → services → (agents, db, llm, sources, email)`. Agents call services/repositories through injected dependencies, never FastAPI. Nothing imports from `api`.

## 4. Frontend layout

```
frontend/
├── src/app/                     # App Router routes
│   ├── (auth)/sign-in/
│   ├── (onboarding)/onboarding/{upload,profile,preferences}/
│   └── (app)/{matches,matches/[matchId],profile,digests,settings}/
├── src/components/{ui,matches,profile,preferences,layout}/
├── src/lib/api/                 # typed client + generated types (schema.d.ts)
├── src/lib/hooks/               # TanStack Query hooks per resource
├── tests/unit/                  # Vitest
└── e2e/                         # Playwright
```

## 5. Decisions (and why)

| Decision | Choice | Why |
|---|---|---|
| Agent framework | LangChain + LangGraph in **Python** | Owner's choice. LangGraph's Python SDK is the most mature (checkpointers, interrupts, testing). Parsing/rendering libraries are stronger in Python too. |
| API framework | FastAPI | Async, Pydantic-native, auto OpenAPI → generated TS types for the frontend. |
| Frontend | Next.js App Router + TypeScript | Mainstream, strong Playwright story, easy deploy. Mostly client components with TanStack Query; server components for static shells. |
| DB | MongoDB (owner's choice) via **PyMongo async API** | Motor is deprecated in favour of PyMongo's native async API. Repositories wrap the driver; models are Pydantic. No heavy ODM. |
| Vector search | MongoDB Atlas Vector Search | Keeps one database. Local dev uses the `mongodb/mongodb-atlas-local` image which supports `$vectorSearch`. |
| LLM | Claude via `langchain-anthropic`. Roles: `reasoning` → `claude-sonnet-5-5`, `extraction` → `claude-haiku-5-5` | Strong structured output; cheaper model for high-volume extraction. Model IDs live in config, never in code. |
| Embeddings | Voyage AI via `langchain-voyageai` (model in config) | Anthropic has no embeddings API; Voyage is Anthropic's recommended partner. Interface allows swapping. |
| Scheduler | APScheduler in a separate worker process, MongoDB job store | Simple, no extra broker for a personal tool. Swap to a queue when SaaS needs it. |
| Auth | Backend-owned **email + one-time code (OTP) only**: user enters email, receives a 6-digit code by email, enters it; httpOnly session cookie. No passwords, no Google/social login, no magic links. `ALLOWED_EMAILS` allowlist in Phase 0/1 | Owner's choice (decision 13). One source of truth for users; no auth vendor needed for a personal tool. |
| Email | `EmailSender` interface; Mailpit in dev/test, Resend in prod | Testable locally; proper deliverability in prod (SPF/DKIM/DMARC, List-Unsubscribe). |
| Resume rendering | DOCX via `python-docx`; PDF from HTML via WeasyPrint | ATS-friendly single-column output; one HTML template drives the preview too. |
| Package managers | `uv` (backend), `pnpm` (frontend) | Fast, lockfile-first. |
| Observability | `structlog` JSON logs; optional LangSmith tracing via env; `agent_runs` collection | Debuggable agent runs without a vendor lock-in. |

Pin exact versions in lockfiles when scaffolding; always use the latest stable releases at that moment and check each library's current docs (APIs move fast in LangGraph and Next.js).

## 6. Configuration

All config is env-driven (`backend/.env`, `frontend/.env.local`; examples in `*.env.example`). Key backend settings:

| Variable | Purpose |
|---|---|
| `MONGODB_URI`, `MONGODB_DB` | Database |
| `ANTHROPIC_API_KEY`, `LLM_MODEL_REASONING`, `LLM_MODEL_EXTRACTION` | LLMs |
| `VOYAGE_API_KEY`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS` | Embeddings |
| `FAKE_LLM` | `1` = deterministic fake chat + embedding models (tests, e2e, offline dev) |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | Aggregator source |
| `EMAIL_PROVIDER` (`mailpit`/`resend`), `RESEND_API_KEY`, `EMAIL_FROM` | Email |
| `SESSION_SECRET`, `SIGNING_SECRET`, `OTP_SECRET`, `ALLOWED_EMAILS` | Auth (sessions, OTP hashing) and signed email links |
| `OTP_TTL_MINUTES` (10), `OTP_MAX_ATTEMPTS` (5), `OTP_RESEND_COOLDOWN_SECONDS` (60) | One-time code policy |
| `FILE_ENCRYPTION_KEY` | Encrypts uploaded documents before writing to GridFS |
| `APP_BASE_URL` | Links in emails. An `https://` value also turns on the Secure session cookie and HSTS |
| `TRUSTED_PROXY_HOPS` (0) | How many proxies in front of the API append to `X-Forwarded-For`. 0 = use the peer address. Set to 1 behind Cloud Run's front end so per-IP limits can't be spoofed |
| `RATE_LIMITS` | Per-route fixed-window limits as `per_user/per_ip/minutes` (defaults in `app/config.py`) |
| `PARSE_TIMEOUT_SECONDS` (30), `MAX_PDF_PAGES` (30), `MAX_DOCX_UNCOMPRESSED_BYTES` (50 MB) | Upload parsing limits |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Optional tracing; user ids are hashed (see `docs/agents.md` 7a) |

## 7. Security and privacy

- Uploaded files are encrypted (Fernet) before GridFS; decrypted only in-process.
- Sign-in codes: 6 random digits (`secrets`), stored only as HMAC-SHA256 with `OTP_SECRET`, expire after 10 min, single use, max 5 wrong attempts per code, a new request invalidates the previous code, 60 s resend cooldown, rate limited per email and IP. The request endpoint always answers the same way so it never reveals whether an email is allowed.
- Session cookie: httpOnly, SameSite=Lax, Secure whenever `APP_BASE_URL` is https. CSRF: same-site cookie + `Origin` check on mutating requests.
- Signed email links (itsdangerous) carry `user_id`, `match_id`, action, expiry (14 days).
- PII scrubbing before any analysis/scoring prompt (see CLAUDE.md rule 6).
- Upload limits: 5 MB, MIME sniffing (not just extension), PDF/DOCX only; parsing capped at 30 pages, 30 s, and DOCX zip-bomb checks (entry count, total size, compression ratio).
- Rate limits (fixed window in the `rate_limits` collection, TTL-expired): OTP verify per IP; upload, paste-a-job, tailor, run-now and export per user. Over the limit = 429 `rate_limited` with `Retry-After`.
- Security headers: the API sends nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` and a deny-all CSP; the web app sends a per-request nonce CSP (`proxy.ts`) plus static headers (`next.config.ts`). HSTS only over https.
- Export and delete endpoints are part of MVP (DPDP / GDPR).

## 8. Deployment (Phase 1)

Docker images for `backend` (one image, two commands: `api`, `worker`) and `frontend`. MongoDB Atlas (M0/M10) for prod since vector search needs Atlas. Host: Google Cloud Run in a dedicated GCP project (api and web as services; scheduled work as Cloud Run jobs started by Cloud Scheduler via `cli tick` / `cli run-ingest`, or optionally the always-on worker; `db-init` as a job), images in Artifact Registry, secrets in Secret Manager, deploys from GitHub Actions via Workload Identity Federation. Steps and the image contract: `docs/deployment.md`.
