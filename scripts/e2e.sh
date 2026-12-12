#!/usr/bin/env bash
# Full-stack end-to-end run: deps → seed → api + worker (FAKE_LLM, fixtures) → Playwright.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="${ROOT}/frontend/test-results/stack-logs"
mkdir -p "$LOG_DIR"

export ENV=test FAKE_LLM=1 EMAIL_PROVIDER=mailpit JOB_SOURCES=fixtures
export MONGODB_URI="${MONGODB_URI:-mongodb://localhost:27017/?directConnection=true}"
export MONGODB_DB="${MONGODB_DB:-jobpilot_e2e}"
export APP_BASE_URL="${APP_BASE_URL:-http://localhost:3000}"
export ALLOWED_EMAILS="${ALLOWED_EMAILS:-ravi.menon@example.com,onboarded.ravi@example.com,onboarding.ravi@example.com,e2e.signin@example.com,digest.ravi@example.com,digest.mobile.ravi@example.com,matches.ravi@example.com,matches.mobile.ravi@example.com,tailor.ravi@example.com,paste.ravi@example.com,privacy.ravi@example.com,learn.ravi@example.com,tracker.ravi@example.com,outreach.ravi@example.com,insights.ravi@example.com}"
export EMBEDDING_DIMENSIONS="${EMBEDDING_DIMENSIONS:-64}"
export LOG_JSON=1
export API_PORT="${API_PORT:-8000}"
export BACKEND_URL="http://localhost:${API_PORT}"

if [[ "${SKIP_COMPOSE:-0}" != "1" ]]; then
  docker compose -f "$ROOT/docker-compose.yml" up -d --wait
fi

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT

cd "$ROOT/backend"
uv run python -m app.cli seed e2e
uv run python -m app.cli run-ingest >"$LOG_DIR/ingest.log" 2>&1 || { cat "$LOG_DIR/ingest.log"; exit 1; }
uv run uvicorn app.main:app --port "$API_PORT" >"$LOG_DIR/api.log" 2>&1 &
pids+=($!)
uv run python -m app.worker >"$LOG_DIR/worker.log" 2>&1 &
pids+=($!)

for _ in $(seq 1 60); do
  curl -fs "$BACKEND_URL/api/v1/health" >/dev/null && break
  sleep 1
done
curl -fs "$BACKEND_URL/api/v1/health" >/dev/null || { echo "api did not start"; cat "$LOG_DIR/api.log"; exit 1; }

cd "$ROOT/frontend"
pnpm exec playwright test "$@"
