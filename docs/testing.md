# Testing strategy

Three layers, plus opt-in LLM evals. Tests are part of every story's definition of done.

| Layer | Backend | Frontend | Runs in CI |
|---|---|---|---|
| Unit | pytest, pure functions and single nodes with fakes | Vitest + React Testing Library + MSW | every push |
| Integration | pytest + real MongoDB (Atlas Local container) + FastAPI `httpx.AsyncClient` + compiled graphs with `FAKE_LLM=1` | Vitest component tests with MSW against the generated API types | every push |
| End-to-end | — | Playwright against the full stack (frontend + api + worker + Mongo + Mailpit) with `FAKE_LLM=1` and fixture job sources | every PR |
| LLM evals | `pytest -m llm_eval` against real models with labelled fixtures | — | manual / nightly, never blocking |

## Golden rules

- **No network in unit or integration tests.** LLMs → `FAKE_LLM=1`; job sources → `respx` with recorded fixtures; email → Mailpit (integration/e2e) or in-memory `FakeEmailSender` (unit).
- **Fixed clock.** Inject a `Clock` dependency; use `time-machine` in backend tests. Scheduling and "posted 1 day ago" logic must not depend on real time.
- **Fictional data only.** The persona is "Ravi Menon, Senior Backend Engineer, 7 yrs, Bangalore" (matches the UI mockups). Fixture resumes live in `backend/tests/fixtures/documents/` (generated, not real people).
- **Never skip, xfail or delete a failing test to get green.** Fix the code or, if the test is wrong, fix the test and explain why in the PR.
- Test names describe behaviour: `test_hard_filter_rejects_onsite_job_when_user_wants_remote_only`.
- Tests assert user-relevant outcomes, not implementation details.

## Backend

Layout:
```
backend/tests/
├── conftest.py          # settings override, FAKE_LLM=1, clock fixture
├── unit/                # mirrors app/ structure
├── integration/
│   ├── conftest.py      # mongo container (session-scoped), per-test database, app client, auth helper
│   ├── api/
│   ├── db/
│   └── agents/
├── fixtures/            # documents/, sources/<source>/*.json, llm/<prompt_id>/*.json, profiles/, jobs/
└── evals/               # labelled sets + llm_eval tests
```

- MongoDB for integration: `testcontainers` starting `mongodb/mongodb-atlas-local` (vector search works). Each test gets a fresh database name; drop it after. If `MONGODB_TEST_URI` is set (CI service container), use it instead of starting a container.
- Markers: `unit`, `integration`, `llm_eval`. `pytest` runs unit+integration; `pytest -m llm_eval` runs evals.
- Coverage target: 85% lines on `app/services`, `app/agents`, `app/sources`; reported, not enforced per file.
- Async: `pytest-asyncio` in auto mode.

### Agents
- **Node unit tests**: call the node function with a hand-built state and fake deps (fake repos, fake model returning a fixed structured object). Assert on the returned partial state.
- **Routing tests**: unit-test each conditional-edge function.
- **Graph integration tests**: compile the graph with real repos (test DB), `FAKE_LLM=1`, an in-memory or Mongo checkpointer; run end-to-end; assert DB side effects and `agent_runs` status. For interrupting graphs, assert `needs_input`, then resume with `Command(resume=...)`.
- **Grounding tests** (tailoring): a table of adversarial fake outputs (invented employer, new metric, unknown skill, changed dates, missing source_ids) must each be rejected by `verify_grounding`. This suite must never shrink.
- **Evals**: `tests/evals/matching/labelled.jsonl` (profile, job, label). Report precision/recall at thresholds 60/75/90. `tests/evals/tailoring/` checks zero unsupported claims across N fixture jobs.

## Frontend

- Vitest + jsdom + React Testing Library. Query by role/label/text, not by test ids, unless no accessible handle exists.
- MSW handlers in `tests/mocks/handlers.ts` typed against `schema.d.ts`. One handler set = the "Ravi" happy path; tests override per case.
- Test hooks (TanStack Query) with a fresh `QueryClient` per test.
- Each component with logic (match card toggle, threshold slider, conflict resolver, upload states) gets tests for its states: loading, empty, error, success.

## End-to-end (Playwright)

- Location: `frontend/e2e/`. Config: `frontend/playwright.config.ts`.
- Stack startup: `make e2e` runs `docker compose up -d`, seeds the DB (`python -m app.cli seed e2e`), starts api + worker with `FAKE_LLM=1`, `EMAIL_PROVIDER=mailpit`, `JOB_SOURCES=fixtures`, then Playwright's `webServer` starts Next.js.
- Auth in e2e: a test-only endpoint `POST /api/v1/test/login` enabled only when `ENV=test` creates a session for a seeded user. Never enabled in production (asserted by a unit test).
- Email assertions: read messages from Mailpit's HTTP API (`http://localhost:8025/api/v1/messages`).
- Projects: Chromium desktop by default; add a mobile viewport project (Pixel 7) for the dashboard and email-link flows.
- Core journeys (each its own spec, added by the story that builds the flow):
  1. `sign-in.spec.ts`: enter email → read the 6-digit code from Mailpit → enter it → lands on upload. Also: wrong code shows an error; resend works after the cooldown.
  2. `onboarding.spec.ts`: upload fixture resume + LinkedIn PDF → resolve title conflict → set preferences → Start my agent.
  3. `digest.spec.ts`: trigger `run-now` → email in Mailpit has ≤ N jobs all ≥ threshold → click "Good fit" link → feedback recorded.
  4. `matches.spec.ts`: dashboard lists matches, show/hide job and company details, open job detail.
  5. `tailored-resume.spec.ts`: open job detail → see "What changed" → download PDF and DOCX.
  6. `paste-job.spec.ts`: paste a JD → get a score and match card.
  7. `privacy.spec.ts`: export JSON; delete account → signed out, data gone.
- Use `getByRole`/`getByLabel`. Traces on first retry; screenshots on failure; 1 retry in CI, 0 locally.

## CI (GitHub Actions)

`.github/workflows/ci.yml`:
1. `backend`: uv sync → ruff check → ruff format --check → mypy → pytest (MongoDB Atlas Local service container).
2. `frontend`: pnpm install → lint → tsc → vitest.
3. `e2e` (needs 1 and 2): compose up → seed → Playwright; upload report artifact.
4. `types-drift`: regenerate OpenAPI types and fail if `schema.d.ts` changed.
