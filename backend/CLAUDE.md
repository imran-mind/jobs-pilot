# Backend (FastAPI + LangGraph + MongoDB)

Read the root `CLAUDE.md` first. This file adds backend-specific rules.

## Stack
Python 3.13 · uv · FastAPI · Pydantic v2 + pydantic-settings · PyMongo async API (not Motor, it is deprecated) · LangChain + LangGraph + `langgraph-checkpoint-mongodb` · `langchain-anthropic` · `langchain-voyageai` · APScheduler (worker) · httpx · structlog · pdfplumber / pypdf / python-docx · WeasyPrint · Jinja2 · itsdangerous · cryptography (Fernet).
Tests: pytest · pytest-asyncio · testcontainers · respx · time-machine · mongomock is **not** used (we test against real MongoDB).

## Commands (run from `backend/`)
```bash
uv sync                                   # install
uv run fastapi dev app/main.py            # API on :8000 (reload)
uv run python -m app.worker               # worker (scheduler)
uv run python -m app.cli --help           # CLI: seed, boards, run-ingest, run-digest, email-preview, usage, runs, doctor, db-init
uv run pytest                             # unit + integration
uv run pytest tests/unit -q               # unit only
uv run pytest -m llm_eval                 # live-LLM evals (needs keys; never in CI by default)
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

## Layout
See `docs/architecture.md` §3. Key rules:
- `app/api/v1/*`: routers only. No business logic, no direct collection access.
- `app/services/*`: business logic. No FastAPI imports. Pure functions where possible (`filters.py`, `scoring.py`, `skills.py`, `dedupe.py`).
- `app/db/repositories/*`: the only place that touches collections. Always scoped by `user_id` for user data.
- `app/agents/<graph>/`: `state.py`, `nodes.py`, `graph.py`, `schemas.py` (see `docs/agents.md`).
- `app/llm/`: the only place that constructs models. Use `get_chat_model(role)` / `get_embeddings()`.
- `prompts/`: prompt files with version headers.

## Patterns to follow
- **Dependency injection**: FastAPI `Depends` for request-scoped deps; agents receive a `Deps` dataclass (`repos`, `models`, `clock`, `settings`) passed into `build_graph(deps)`.
- **Background runs**: API creates an `agent_runs` row, schedules the graph via `asyncio.create_task` in a supervised runner (`app/agents/runner.py`), returns `202 {run_id}`. The runner updates status and catches/logs errors. (Worker uses the same runner.)
- **Structured LLM output**: `model.with_structured_output(Schema, include_raw=False)`; validate; on validation failure retry once, then fail the node with a clear error.
- **Metadata on every LLM call**: `config={"metadata": {"user_id", "run_id", "graph", "node", "prompt_id"}}` so `llm_usage` is complete.
- **PII**: call `pii.scrub()` before sending profile or JD text to scoring/analysis prompts.
- **Time**: inject `Clock`; never call `datetime.now()` directly in services or nodes.
- **Indexes**: add to `app/db/indexes.py`; they're applied at startup and in test setup.

## Testing
Follow `docs/testing.md`. Every new:
- pure function → unit tests with edge cases (table-driven `pytest.mark.parametrize`).
- node → unit test with fake deps.
- endpoint → integration test via `httpx.AsyncClient` (happy path, auth required, validation error, other user's data is invisible).
- repository → integration test against Mongo.
- graph → integration test with `FAKE_LLM=1`.
- source connector → `respx` test with recorded fixture payloads.

When `FAKE_LLM=1`, add or update fixtures under `tests/fixtures/llm/<prompt_id>/` for any new structured-output call so the fake returns realistic data.

## Gotchas
- `$vectorSearch` only works on Atlas / Atlas Local, and the index must exist (`app.cli db-init`). Tests create it in the session fixture and wait until it is queryable.
- LangGraph `interrupt()` requires a checkpointer and a stable `thread_id`; resume with `Command(resume=...)` on the same thread.
- WeasyPrint (tailored resume PDFs) needs system libraries: on Debian/Ubuntu `apt-get install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libfontconfig1` (plus a font package such as `fonts-dejavu-core` in slim images); on macOS `brew install pango`. The backend Dockerfile must install the same packages.
- GridFS files are encrypted; always go through `app/db/files.py`.
