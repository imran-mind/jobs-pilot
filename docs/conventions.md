# Coding conventions

## General
- Small, focused PRs: one story per PR.
- Names say what things are in product language: `match`, `profile`, `digest`, `tailored_resume`, `preferences`. Use the same words in code, API, UI and docs.
- No dead code, commented-out code or TODOs without an issue number (`# TODO(#42): ...`).
- Config via env/settings only. No magic numbers for business rules: weights, thresholds, cadences live in `app/config.py` (backend) or `src/lib/constants.ts` (frontend).
- Errors are explicit: domain errors are typed exceptions (backend) or discriminated results (frontend), mapped to user-facing messages at the edge.

## Git
- Branches: `feat/<issue>-<slug>`, `fix/<issue>-<slug>`, `chore/<issue>-<slug>`, `docs/<slug>`.
- Commits: Conventional Commits, e.g. `feat(matching): add hard location filter (#31)`. Scopes: `backend`, `frontend`, `agents`, `matching`, `profile`, `sources`, `digest`, `tailoring`, `auth`, `infra`, `docs`.
- PR title = squash commit message. Body uses `.github/pull_request_template.md`.

## Python (backend)
- Python 3.13, `uv` for deps (`uv add`, never pip), `pyproject.toml` is the single config.
- Lint/format: `ruff check` + `ruff format` (line length 100). Types: `mypy --strict` on `app/`.
- Full type hints everywhere. `from __future__ import annotations` not needed on 3.13.
- Pydantic v2 for every boundary: API schemas (`app/schemas`), domain models (`app/models`), LLM structured outputs (`agents/*/schemas.py`). Keep the three separate even if similar; map explicitly.
- Async all the way for I/O (PyMongo async, httpx). No sync DB calls in request paths. CPU-heavy work (PDF render, text extraction) runs in `asyncio.to_thread`.
- FastAPI routers stay thin: validate, call one service function, map result to a schema. Dependencies via `Depends` (current user, repos, services).
- Services receive collaborators via constructor or function args (repos, clock, model factory). No module-level singletons except settings and the Mongo client.
- Repositories: one per collection, return domain models, always take `user_id` for user-owned data.
- Logging: `structlog`, `log = structlog.get_logger(__name__)`; key-value events (`log.info("digest.sent", user_id=..., count=...)`). Never log resume text, emails or phone numbers.
- Exceptions: subclass `AppError(code, message, status)`; one handler maps them to the error envelope.
- Imports: absolute (`from app.services.scoring import ...`).
- Dates: `datetime.now(tz=UTC)` via injected `Clock`. Never naive datetimes.

## TypeScript (frontend)
- TypeScript `strict: true`, no `any` (use `unknown` + Zod). ESLint (Next.js config + `@typescript-eslint`), Prettier.
- Server state: TanStack Query hooks in `src/lib/hooks/use-<resource>.ts`. Never `fetch` in components directly; use `src/lib/api/client.ts` (typed via `schema.d.ts`).
- Forms: React Hook Form + Zod resolver. Validation schemas mirror API constraints.
- Components: function components, named exports, one component per file, `kebab-case.tsx` file names, `PascalCase` component names. Co-locate small subcomponents.
- Styling: Tailwind utility classes + shadcn/ui primitives. Follow `docs/ui-guidelines.md`. No inline `style` except dynamic values.
- Accessibility: real `<button>`, `<a>`, `<label>`; visible focus; every icon-only button has `aria-label`; keyboard reachable toggles (`aria-expanded` on show/hide).
- Client components only where interactivity is needed (`"use client"` at the leaf).
- Dates/money formatting through `src/lib/format.ts` (`Intl`), using the user's timezone and the posting's currency.

## API
- Follow `docs/api.md` conventions (error envelope, pagination, 202 + run id).
- Any API change: update the Pydantic schema, run `make gen-types`, update `docs/api.md`, and fix the frontend in the same PR.

## Prompts
- One file per prompt in `backend/prompts/<graph>/<node>.md` with a version header. Bump the version on any change and note it in the PR.
- Prompts must say: use only the provided data; return the schema; never invent facts.
