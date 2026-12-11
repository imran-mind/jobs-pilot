# JobPilot (job-finder monorepo)

JobPilot is a personal AI job-finding agent. The user uploads a resume and LinkedIn PDF once; every morning the agent finds the few jobs that really fit, explains why with a match %, and prepares a tailored resume for each, delivered as one email digest and a small web app.

Read `docs/product-vision.md` for the why. This file is the how.

## Repo layout

```
.                      # repo root = the "job-finder" monorepo
├── CLAUDE.md          # you are here (rules for the whole repo)
├── docs/              # design docs: read the ones your task touches
├── frontend/          # Next.js + TypeScript web app      → see frontend/CLAUDE.md
├── backend/           # FastAPI + LangGraph agents + workers → see backend/CLAUDE.md
├── infra/gcp/         # Terraform + bootstrap for the GCP deployment → see docs/deployment.md
├── docker-compose.yml # local MongoDB (Atlas Local, with vector search) + Mailpit
├── Makefile           # one entry point for common commands
└── .claude/commands/  # project slash commands, e.g. /implement-story
```

## Stack at a glance

| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router) · TypeScript strict · Tailwind CSS · shadcn/ui · TanStack Query · Zod · pnpm |
| Backend API | Python 3.13 · FastAPI · Pydantic v2 · uv |
| Agents | LangChain + LangGraph (Python) · Claude via `langchain-anthropic` |
| Database | MongoDB (PyMongo async API) · Atlas Vector Search · GridFS for uploads · LangGraph MongoDB checkpointer |
| Workers | Separate Python worker process with APScheduler (job ingestion + per-user digests) |
| Email | Provider behind an interface: Mailpit locally, Resend in production |
| Tests | Backend: pytest (unit + integration with a real MongoDB). Frontend: Vitest + React Testing Library + MSW. End-to-end: Playwright |

Why these choices: `docs/architecture.md` → "Decisions".

## Common commands (from the repo root)

```bash
make up            # start MongoDB + Mailpit (docker compose)
make dev           # run backend API, worker and frontend together
make test          # all unit + integration tests (backend and frontend)
make e2e           # Playwright end-to-end tests against the full stack in FAKE_LLM mode
make lint          # ruff + mypy + eslint + tsc
make gen-types     # regenerate frontend API types from the backend OpenAPI schema
```

Package-level commands are in `backend/CLAUDE.md` and `frontend/CLAUDE.md`. If a `make` target does not exist yet, the story you are working on may be the one that creates it.

## Docs map (read before you build)

| Doc | Read it when |
|---|---|
| `docs/product-vision.md` | You need the product intent, user persona, or a feature's purpose |
| `docs/architecture.md` | Any cross-cutting work, new service, new process, deployment |
| `docs/data-model.md` | You touch MongoDB collections, indexes or Pydantic models |
| `docs/api.md` | You add or call an HTTP endpoint (frontend or backend) |
| `docs/agents.md` | You touch anything in `backend/app/agents/` or any LLM call |
| `docs/job-sources.md` | You touch job ingestion or a source connector |
| `docs/testing.md` | Always, before writing tests |
| `docs/conventions.md` | Always, before writing code |
| `docs/ui-guidelines.md` | Any frontend or email UI work |
| `docs/email-deliverability.md` | Email sending, headers, or production email setup |
| `docs/hosting.md` | Docker images, Atlas, secrets, backups, running outside a laptop |
| `docs/runbook-phase0.md` | Running it for real for the first user (keys, doctor, daily checks) |
| `docs/decisions.md` | Before changing a decision already made |
| `docs/deployment.md` | You touch Dockerfiles, CI deploys, env vars/secrets, or `infra/` |
| `docs/backlog.md` | Picking the next story: story ID → issue number, in build order |

## Non-negotiable product rules

These come from the owner. Do not "improve" them away.

1. **Never fabricate in tailored resumes.** No invented experience, skills, titles, dates, employers or metrics. Every line must trace to a Profile Context item (`source_ids`). A grounding check must pass before a resume is saved. If it can't pass, ship the untailored version, never a guessed one.
2. **No LinkedIn scraping and no logging in as the user** anywhere. LinkedIn is only a profile input via the user's own PDF export; a LinkedIn URL is stored as a link only. Jobs come from official APIs and public ATS boards (`docs/job-sources.md`).
3. **No automatic applying or messaging** on the user's behalf. We link out; the user clicks.
4. **Preferences are hard filters.** A job outside location / work mode / salary floor / work authorization / excluded industries is never sent, however good the skills match.
5. **Never pad the digest.** Send only jobs at or above the user's match threshold, up to their max count. Fewer is fine.
6. **Minimise PII sent to LLMs.** Strip phone, email, street address before scoring or analysis prompts (`app/llm/pii.py`). Re-add only when rendering the final resume.
7. **Delete means delete.** "Delete account" removes the user's documents, profile, matches, resumes, feedback and runs.
8. **Sign-in is email + one-time code only.** No Google/social login, no passwords, no magic links.
9. **Personal tool first, multi-user data model.** Every user-owned document has `user_id`, and every query filters by it, even though Phase 0/1 has one user. No billing or admin UI yet.
10. **One profile per user** for now. Do not add multi-profile support.
11. **Track LLM cost from day one.** Every LLM call goes through the shared model factory so usage lands in `llm_usage`.

## How to work on a story

Backlog lives in GitHub issues (labels `type:epic`, `type:story`, `epic:*`, `area:*`, `phase:*`). Use `/implement-story <issue-number>` or follow the same steps:

1. Read the issue fully, including **Dependencies**. If a dependency is not merged, stop and say so.
2. Read the docs the issue lists, plus the `CLAUDE.md` of each package you touch.
3. Create a branch: `feat/<issue-number>-<short-slug>` (or `fix/…`, `chore/…`).
4. Write or update tests from the issue's **Tests** section first, see them fail, then implement.
5. Keep the change to the issue's scope. If you find more work, note it in the PR under "Follow-ups"; don't do it.
6. Run `make lint` and the relevant tests until green. Never skip, delete or weaken a test to get green.
7. If you changed an API, run `make gen-types` and update `docs/api.md`. If you changed a collection, update `docs/data-model.md`. Docs and code change in the same PR.
8. Open a PR titled `<type>(<area>): <summary> (#<issue>)` with `Closes #<issue>` in the body.

### Definition of done

- Every acceptance criterion in the issue is met and checked off in the PR description.
- Unit tests for new logic; integration tests for new endpoints, repositories and graphs; a Playwright test for new user-facing flows.
- `make lint` and tests pass locally and in CI.
- No secrets, real resumes or real personal data committed. Test fixtures use the fictional persona "Ravi Menon".
- Docs updated where behaviour or contracts changed.

## Things to avoid

- Don't call an LLM provider SDK directly. Use `app.llm.models.get_chat_model(role)` (see `docs/agents.md`).
- Don't let tests hit real LLMs, job APIs or email. Unit and integration tests use fakes (`FAKE_LLM=1`, `respx`, Mailpit). Live-LLM evals are opt-in (`pytest -m llm_eval`).
- Don't add a new dependency when the stack already covers the need. If you must, say why in the PR.
- Don't store files on local disk in the API process. Uploads go to GridFS.
- Don't use `print` for logs. Use the structured logger.
