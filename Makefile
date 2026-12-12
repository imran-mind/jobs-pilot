SHELL := /bin/bash
.DEFAULT_GOAL := help

BACKEND_READY := $(wildcard backend/pyproject.toml)
FRONTEND_READY := $(wildcard frontend/package.json)

define need_backend
	@if [ -z "$(BACKEND_READY)" ]; then echo "backend not yet available (scaffolded in S02 #13)"; exit 0; fi
endef
define need_frontend
	@if [ -z "$(FRONTEND_READY)" ]; then echo "frontend not yet available (scaffolded in S04 #15)"; exit 0; fi
endef

.PHONY: help up down dev test test-backend test-frontend lint e2e eval-matching eval-feedback gen-types db-init seed install

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

up: ## Start MongoDB (Atlas Local) + Mailpit and wait until healthy
	docker compose up -d --wait

down: ## Stop local dependencies
	docker compose down

install: ## Install backend and frontend dependencies
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv sync; else echo "backend not yet available"; fi
	@if [ -n "$(FRONTEND_READY)" ]; then cd frontend && pnpm install; else echo "frontend not yet available"; fi

dev: ## Run api, worker and web together (honcho, Procfile.dev)
	uvx honcho start -f Procfile.dev

test: test-backend test-frontend ## All unit + integration tests

test-backend:
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run pytest; else echo "backend not yet available"; fi

test-frontend:
	@if [ -n "$(FRONTEND_READY)" ]; then cd frontend && pnpm test; else echo "frontend not yet available"; fi

lint: ## ruff + mypy + eslint + tsc
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app; else echo "backend not yet available"; fi
	@if [ -n "$(FRONTEND_READY)" ]; then cd frontend && pnpm lint && pnpm typecheck; else echo "frontend not yet available"; fi

gen-types: ## Regenerate frontend API types from the backend OpenAPI schema
	$(need_backend)
	$(need_frontend)
	@if [ -n "$(BACKEND_READY)" ] && [ -n "$(FRONTEND_READY)" ]; then \
		cd backend && uv run python -m app.cli openapi > ../frontend/openapi.json && \
		cd ../frontend && pnpm gen:types; fi

db-init: ## Create MongoDB indexes, including vector search indexes
	$(need_backend)
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run python -m app.cli db-init; fi

seed: ## Seed the local database with the fictional persona (Ravi Menon)
	$(need_backend)
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run python -m app.cli seed dev; fi

eval-matching: ## Matching precision/recall on the labelled set (deterministic; FULL=1 adds live LLM)
	$(need_backend)
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run python -m tests.evals.matching.harness $(if $(FULL),--full,); fi

eval-feedback: ## Precision before/after learning from labelled feedback (S66)
	$(need_backend)
	@if [ -n "$(BACKEND_READY)" ]; then cd backend && uv run python -m tests.evals.feedback.harness; fi

e2e: ## Playwright end-to-end tests against the full stack (FAKE_LLM mode)
	$(need_frontend)
	@if [ -n "$(FRONTEND_READY)" ]; then ./scripts/e2e.sh; fi
