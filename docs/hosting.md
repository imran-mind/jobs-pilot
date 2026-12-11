# Hosting: images, database, secrets, backups

How JobPilot runs outside a laptop. The recommended host is **Google Cloud Run** (one GCP project, `asia-south1`); its Terraform, CI deploy workflow and step-by-step guide live in `docs/deployment.md` and `infra/gcp/`. This doc covers what any host needs: the two images, MongoDB Atlas, the secrets, email, backups, and a single-VM fallback (`docker-compose.prod.yml`).

## 1. Images

### Backend (`backend/Dockerfile`)

One image, three commands. Multi-stage: a build stage installs a standalone CPython 3.13 and the locked dependencies with `uv`; the runtime is Ubuntu 24.04 with WeasyPrint's system libraries (Pango, HarfBuzz, fontconfig) and fonts (Inter, DejaVu, Liberation). Runs as uid `10001`, under `tini`.

| Command | What runs | Health |
|---|---|---|
| `api` (default) | `uvicorn app.main:create_app --factory` on `$PORT` (default 8080) | `GET /api/v1/health` (200 with `db: ok`) |
| `worker` | APScheduler: job ingestion every `INGEST_INTERVAL_MINUTES`, digest tick every minute | `GET /healthz` on `$PORT` (200, or 503 while stopping) |
| `cli <command>` | `python -m app.cli <command>`, e.g. `cli db-init`, `cli usage report --days 30`, `cli runs show <id>` | exit code |

- `ENV=production` is the image default. In production the process refuses to start with the dev secrets or `FAKE_LLM=1`.
- **Graceful shutdown.** On SIGTERM the worker stops the scheduler, cancels in-flight agent runs (they are marked `failed` with "interrupted by shutdown"; digests are idempotent per user per day, so the next tick picks them up) and exits within ~8 s (`WORKER_SHUTDOWN_SECONDS`), inside Cloud Run's 10 s window. The API drains requests for up to 8 s.
- Run exactly **one** worker. Ingestion takes a Mongo lease, so a second worker is safe but wasteful.

### Web (`frontend/Dockerfile`)

Next.js `standalone` output on Node 22 Alpine, `node server.js` on `$PORT`, uid `10001`.

- Build arg **`API_ORIGIN`** (required): the backend origin that `/api/*` is rewritten to, e.g. `https://jobspilot-api-xxxx.a.run.app`. Next bakes rewrites in at build time, so build one image per environment. An `https://` origin also turns on HSTS.
- The browser only ever talks to the web origin; cookies stay first-party.

### Building behind a TLS-inspecting proxy

Both Dockerfiles accept an optional BuildKit secret `extra_ca` (a CA bundle) that is used only during downloads. CI doesn't need it.

```bash
docker build --secret id=extra_ca,src=/path/to/ca.crt -t jobpilot-backend backend
```

## 2. MongoDB Atlas

Vector search needs Atlas (or Atlas Local in dev). Phase 0/1 fits an **M10** in the same region as the app (`asia-south1` / Mumbai); M0 works for trying it out but has no backups and tight limits.

1. Create a project and cluster; create a database user with `readWrite` on the app database only.
2. Network access: allow the host's egress IPs (Cloud Run: a Serverless VPC connector with Cloud NAT and a static IP, or `0.0.0.0/0` with a strong password while testing).
3. Set `MONGODB_URI` (the `mongodb+srv://` string) and `MONGODB_DB` (e.g. `jobpilot`).
4. Create collections, indexes and the Atlas Vector Search indexes:
   ```bash
   docker run --rm --env-file backend/.env.prod jobpilot-backend cli db-init
   ```
   On Cloud Run this is the `db-init` job. Run it after every deploy that changes `app/db/indexes.py` (it is idempotent).

## 3. Secrets and settings

Secrets come from the host's secret store (Secret Manager on GCP), never from the repo or the image.

| Variable | Secret? | Notes |
|---|---|---|
| `MONGODB_URI` | yes | Atlas SRV string |
| `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY` | yes | LLM and embeddings |
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | yes | Aggregator source |
| `RESEND_API_KEY` | yes | Email in production |
| `SESSION_SECRET`, `SIGNING_SECRET`, `OTP_SECRET` | yes | 32+ random bytes each: `openssl rand -hex 32` |
| `FILE_ENCRYPTION_KEY` | yes | Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Losing it makes stored uploads unreadable. |
| `ALLOWED_EMAILS` | yes | Comma-separated sign-in allowlist |
| `LANGSMITH_API_KEY` | yes, optional | Only with `LANGSMITH_TRACING=true` |
| `ENV` | no | `production` (image default) |
| `APP_BASE_URL` | no | Public web URL. Must be `https://` in production: it turns on the Secure cookie and HSTS, and builds email links |
| `MONGODB_DB` | no | e.g. `jobpilot` |
| `EMAIL_PROVIDER`, `EMAIL_FROM` | no | `resend`, `JobPilot <digest@your-domain>` |
| `TRUSTED_PROXY_HOPS` | no | How many proxies append to `X-Forwarded-For` before the API. 0 trusts nothing (per-IP limits then use the proxy's address). Check one real request's header after the first deploy and set it so the left-over entry is the browser's IP |
| `JOB_SOURCES`, `ADZUNA_COUNTRIES` | no | Which sources to poll |

## 4. Email (Resend)

Verify a sending domain in Resend and add its SPF, DKIM and DMARC records; then set `EMAIL_FROM` on that domain. Full checklist, headers and testing: `docs/email-deliverability.md`.

## 5. Backups and restore

- **Atlas M10+:** turn on Cloud Backup (continuous or daily snapshots, keep 7+ days). Restore from the Atlas UI into a new cluster, then point `MONGODB_URI` at it.
- **Any tier, belt and braces:** a weekly logical dump to a private bucket:
  ```bash
  mongodump --uri "$MONGODB_URI" --db jobpilot --gzip --archive=jobpilot-$(date +%F).archive.gz
  # restore
  mongorestore --uri "$MONGODB_URI" --gzip --archive=jobpilot-2026-12-11.archive.gz --nsInclude 'jobpilot.*'
  ```
  Dumps hold personal data and encrypted uploads: keep them in a private, encrypted bucket with a lifecycle rule (e.g. delete after 30 days), and remember that "delete my account" does not reach old dumps until they expire.
- Back up `FILE_ENCRYPTION_KEY` separately (password manager). Without it, uploads in a restored database can't be decrypted.

## 6. Single VM with `docker-compose.prod.yml`

For a quick private deployment (or to try the production images locally):

```bash
cp backend/.env.example backend/.env.prod      # fill in real values, ENV=production
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml run --rm api cli db-init
```

It runs `api`, `worker` and `web` with healthchecks and restarts, against Atlas. Put a TLS reverse proxy (Caddy is simplest) in front of port 3000 and set `APP_BASE_URL` to its `https://` URL.
