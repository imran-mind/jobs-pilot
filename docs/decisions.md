# Decision log

Append new decisions at the bottom. Don't change a decision without the owner's say-so; add a new row that supersedes it.

| # | Date | Decision | Decided by | Notes |
|---|---|---|---|---|
| 1 | 2026-12-11 | MVP covers all markets: India, remote-global, US/EU | Imran | Sources need global reach; location, timezone, currency and work authorization are key filters |
| 2 | 2026-12-11 | Tech roles assumed for MVP (still open) | Assumed | Skill taxonomy and resume templates tuned for tech first |
| 3 | 2026-12-11 | Personal tool first, SaaS later only if it works | Imran | Multi-user data model; no billing/admin yet |
| 4 | 2026-12-11 | Freemium when it becomes SaaS | Imran | Track LLM cost per user from day one |
| 5 | 2026-12-11 | One profile per user | Imran | Multi-track profiles are later backlog |
| 6 | 2026-12-11 | No LinkedIn scraping; LinkedIn = user's PDF export + stored URL | Vision doc | Jobs from aggregator APIs and ATS boards |
| 7 | 2026-12-11 | Never fabricate in tailored resumes; grounding check required | Vision doc | Fallback to untailored resume if grounding fails |
| 8 | 2026-12-11 | Monorepo: `frontend/` + `backend/` | Imran | Repo root is the job-finder monorepo |
| 9 | 2026-12-11 | MongoDB | Imran | Atlas Vector Search for embeddings |
| 10 | 2026-12-11 | LangChain + LangGraph for agents | Imran | Python, so backend is Python/FastAPI |
| 11 | 2026-12-11 | Unit + integration tests, Playwright e2e | Imran | See docs/testing.md |
| 12 | 2026-12-11 | Next.js + TypeScript frontend, FastAPI backend, Claude models, Voyage embeddings, APScheduler worker, backend-owned auth | Claude (stack defaults) | Change freely before the related story starts; see docs/architecture.md §5 |
| 13 | 2026-12-11 | Sign-in is **email + one-time code (OTP) only**. No Google login, no magic links, no passwords. Supersedes the auth method in #12 | Imran | 6-digit code by email, 10 min expiry, 5 attempts; see docs/architecture.md §7 |

## Digest scheduling lives in MongoDB, not in per-user APScheduler jobs (11 Dec 2026)

S48 asked for one APScheduler job per user. The API process (activate, pause, preferences) and the worker are separate processes, and on Cloud Run either can restart at any time, so an in-memory or job-store schedule owned by the worker would need cross-process sync. Instead each user's next slot is a field on the user (`agent.next_run_at`), computed with zoneinfo, and the worker runs one APScheduler job (`digest_tick`, every minute) that claims due users atomically. Same behaviour (time, timezone, frequency, pause, DST), fewer moving parts. Revisit if there are thousands of users.
