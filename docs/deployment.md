# Deployment (Google Cloud)

Status: v1 (11 Dec 2026). Owner: Imran. Host chosen for `docs/architecture.md` §8.

JobsPilot runs in its **own GCP project** (nothing shared with other work), region `asia-south1` (Mumbai), with two environments in that project: **staging** (every push to `main`) and **prod** (a published GitHub release).

The Dockerfiles, `docker-compose.prod.yml`, Atlas, secrets and backups are in `docs/hosting.md` (S64, #75). This page covers the GCP side and the image contract those Dockerfiles meet.

## What runs where

| Piece | GCP resource | Notes |
|---|---|---|
| Web (Next.js) | Cloud Run service `jobspilot-web[-staging]` | Public. Rewrites `/api/*` to the API, so the browser sees one origin and the session cookie is first-party. Scales to 0. |
| API (FastAPI) | Cloud Run service `jobspilot-api[-staging]` | Public (auth is the app's email one-time code). Scales to 0. |
| Scheduled work | Default (`schedule_mode = "scheduler"`): Cloud Scheduler starts Cloud Run jobs `jobspilot-tick` (`cli tick`: due digests + weekly insights, every 15 min) and `jobspilot-ingest` (`cli run-ingest`, every 3 h). Alternative `"worker"`: the always-on APScheduler service `jobspilot-worker` (1 instance, CPU always on). | Prod only; staging uses `"none"` and runs jobs by hand. Both paths call the same idempotent code, so switching is safe. |
| db-init | Cloud Run job `jobspilot-db-init[-staging]` | Runs `app.cli db-init` (indexes + vector search index) before every deploy. |
| Images | Artifact Registry `asia-south1-docker.pkg.dev/<project>/jobspilot` | `backend:<sha>` (one image, three commands), `frontend-<env>:<sha>`. Old versions cleaned after 30 days. |
| Secrets | Secret Manager, one secret per key per env (`MONGODB-URI-staging`, `MONGODB-URI`, …) | Values are added by hand. Only the backend runtime service account can read them. |
| Database | MongoDB Atlas (not GCP-managed) | Atlas cluster on GCP `asia-south1`. Vector search needs Atlas. |
| Email | Resend | Verified sending domain. |
| CI/CD | GitHub Actions `.github/workflows/deploy-gcp.yml` | Keyless: Workload Identity Federation, only `imran-mind/jobs-pilot` can assume the deployer. |
| Infra | Terraform in `infra/gcp/terraform`, state in a GCS bucket | Applied by hand by the owner; CI never runs Terraform. |

Identities, least privilege:

- `jobspilot-backend[-staging]`: reads its env's secrets, writes logs/metrics. Nothing else.
- `jobspilot-web[-staging]`: logs/metrics only. No secrets.
- `jobspilot-scheduler`: may start the tick and ingest jobs, nothing else.
- `gh-deployer`: `run.developer`, `artifactregistry.writer`, and may act as the two runtime SAs. Cannot read secrets or change IAM.

## Image contract

- **backend image**: entrypoint takes a first argument: `api` (FastAPI on `$PORT`, health at `/api/v1/health`), `worker` (APScheduler loop **and** a tiny HTTP server on `$PORT` answering `GET /healthz`, because Cloud Run probes it), `cli …` (passes the rest to `python -m app.cli`). Non-root. Handle `SIGTERM`: Cloud Run gives 10 s before killing.
- **frontend image**: Next.js `output: "standalone"`, listens on `$PORT`. Build arg `API_ORIGIN` is the API URL used in the `/api/:path*` rewrite (rewrites are fixed at build time, so the frontend image is built per environment). Same value is also set as a runtime env var.
- Both read config only from env vars (`docs/architecture.md` §6). Non-secret backend vars come from `infra/gcp/terraform/envs/<env>.tfvars` (`backend_env`). Terraform sets `ENV=production` (staging too: the app only knows development/test/production, and production refuses dev secrets and `FAKE_LLM`), `APP_BASE_URL` (the https web URL, which turns on the Secure cookie and HSTS), `EMAIL_PROVIDER=resend`, `EMAIL_FROM` (from `email_from`) and `FAKE_LLM=false`. Logs are JSON outside development by default. `PORT` is set by Cloud Run and the worker's health server reads it.
- `TRUSTED_PROXY_HOPS` stays 0 (unset) until a real `X-Forwarded-For` has been inspected on Cloud Run (requests reach the API through the web service's rewrite as well as Google's front end); then set it in `backend_env` so per-IP rate limits see the client IP.

## One-time setup

You need: `gcloud` (logged in as the owner), Terraform ≥ 1.9, a GCP billing account, a MongoDB Atlas account, a Resend account with a domain you control.

### 1. Create the project and state bucket

```bash
# Sign in with the Google account that owns the free trial (start it at console.cloud.google.com first)
gcloud auth login <account> && gcloud auth application-default login
gcloud config set account <account>
gcloud billing accounts list           # pick the billing account
PROJECT_ID=jobspilot-<something-unique> BILLING_ACCOUNT=XXXXXX-XXXXXX-XXXXXX ./infra/gcp/bootstrap.sh
```

This creates the project, links billing, enables the bootstrap APIs, creates `gs://<project>-tfstate` (versioned, private) and writes `infra/gcp/terraform/envs/{prod,staging}.backend.hcl` (git-ignored). It also prints a budget-alert command: run it.

### 2. Apply Terraform, first pass (no services yet)

```bash
cd infra/gcp/terraform
export TF_VAR_project_id=$PROJECT_ID
export TF_VAR_email_from='JobPilot <digest@your-domain>'   # Resend-verified domain

# prod first: it creates the shared registry, WIF pool and deployer SA
terraform init -reconfigure -backend-config=envs/prod.backend.hcl
terraform apply -var-file=envs/prod.tfvars

terraform init -reconfigure -backend-config=envs/staging.backend.hcl
terraform apply -var-file=envs/staging.tfvars
```

Commit `infra/gcp/terraform/.terraform.lock.hcl` after the first `init`.

### 3. MongoDB Atlas

1. Create a project `jobspilot` and a cluster on **Google Cloud, Mumbai (asia-south1)**. M0 (free) is fine for Phase 0/1; move to M10 for backups.
2. Create a database user per environment (`jobspilot-prod`, `jobspilot-staging`) with `readWrite` on its own database only (`jobpilot`, `jobpilot_staging`).
3. Network access: Cloud Run has no fixed egress IP, so allow `0.0.0.0/0` and rely on TLS + strong generated passwords. Follow-up when it matters: Direct VPC egress + Cloud NAT with a static IP, then allowlist only that IP.
4. The vector search index is created by `db-init` on deploy.
5. Backups: M10+ continuous backups; on M0, a weekly `mongodump` (S64 adds the command).

### 4. Resend

Add and verify your sending domain (SPF, DKIM, DMARC records in your DNS). Create an API key with "sending access" only. Its address is `TF_VAR_email_from` (step 2).

### 5. Add secret values

For each env (secret IDs in `terraform output secret_ids`; prod has no suffix, staging ends in `-staging`):

```bash
add() { printf '%s' "$2" | gcloud secrets versions add "$1" --data-file=- --project $PROJECT_ID; }
gen() { python3 -c 'import secrets;print(secrets.token_urlsafe(48))'; }

add MONGODB-URI-staging      'mongodb+srv://jobspilot-staging:…@…/?retryWrites=true&w=majority'
add ANTHROPIC-API-KEY-staging 'sk-ant-…'
add VOYAGE-API-KEY-staging    '…'
add ADZUNA-APP-ID-staging     '…'
add ADZUNA-APP-KEY-staging    '…'
add RESEND-API-KEY-staging    're_…'
add ALLOWED-EMAILS-staging    'you@example.com'
add SESSION-SECRET-staging    "$(gen)"
add SIGNING-SECRET-staging    "$(gen)"
add OTP-SECRET-staging        "$(gen)"
add FILE-ENCRYPTION-KEY-staging "$(python3 -c 'from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())')"
```

Use **different** generated secrets per env, and a separate Anthropic key per env so cost is visible. Never paste secrets into the repo, tfvars or chat. `LANGSMITH-API-KEY[-staging]` is optional: add a value, then list it in `mount_optional_secrets`.

Rotating a secret: add a new version, then redeploy (or `gcloud run services update … --update-secrets`), then disable the old version.

### 6. Apply Terraform, second pass (services)

```bash
terraform init -reconfigure -backend-config=envs/staging.backend.hcl
terraform apply -var-file=envs/staging.tfvars -var deploy_services=true
# same for prod with envs/prod.*
```

Services start on a placeholder image until CI deploys. Put `deploy_services = true` into the tfvars once this works.

### 7. Connect GitHub Actions

From `terraform output` (prod state), set **repository variables** (Settings → Secrets and variables → Actions → Variables; these are not secrets):

| Variable | Value |
|---|---|
| `GCP_PROJECT_ID` | the project ID |
| `GCP_REGION` | `asia-south1` |
| `GCP_WIF_PROVIDER` | `workload_identity_provider` output |
| `GCP_DEPLOYER_SA` | `deployer_service_account` output |

Create GitHub environments `staging` and `prod`; on `prod` add yourself as a required reviewer.

Until `GCP_PROJECT_ID` is set, and until both Dockerfiles exist, the workflow skips itself, so it is safe to merge early.

## Deploying

- **Staging**: merge to `main`. The workflow builds `backend:<sha>` and `frontend-staging:<sha>`, runs `db-init`, deploys api/worker/web, then smoke-tests `/` and `/api/v1/health` through the web URL.
- **Prod**: publish a GitHub release (or run the workflow by hand with `prod`), approve the `prod` environment.
- **Rollback**: `gcloud run services update-traffic jobspilot-api --to-revisions=<previous-revision>=100 --region asia-south1` (same for web/worker), or re-run the workflow on an older release.
- **Run a job by hand**: `gcloud run jobs execute jobspilot-tick --region asia-south1 --wait` (prod), or on staging `gcloud run jobs execute jobspilot-db-init-staging --region asia-south1 --args=cli,run-digest,--user,you@example.com --wait`.
- **Post-deploy check**: `gcloud run jobs execute jobspilot-db-init-staging --region asia-south1 --args=cli,doctor --wait`, then read its logs.
- **Logs**: `gcloud run services logs read jobspilot-api --region asia-south1`, or Logs Explorer filtered by `resource.labels.service_name`.

## Cost and the free plan

Set up on a **new Google account's free trial** ($300 credit for 90 days, no charges during the trial; [Google Cloud free features](https://docs.cloud.google.com/free)), everything here costs $0 for the first 90 days. After that, with the default `schedule_mode = "scheduler"`, expect a few dollars a month or less:

- api and web scale to zero and use request-based billing, which has a monthly free tier (180,000 vCPU-seconds, 2 million requests): one user stays inside it.
- `tick` (every 15 min) and `ingest` (every 3 h) are Cloud Run jobs. Jobs are not listed in the free tier, so they are billed per second while running: roughly 50,000 to 100,000 vCPU-seconds a month, on the order of $1 to $2. Lengthen `tick_schedule` / `ingest_schedule` to spend less.
- Cloud Scheduler: two jobs, inside its free allowance per billing account.
- Secret Manager: 6 secret versions free, then about $0.06 each a month: roughly $1 with staging, less without.
- Artifact Registry: 0.5 GB free; old images are deleted after 30 days.
- Atlas M0 and the Resend free plan: free. LLM and Voyage usage are paid to those providers, tracked in `llm_usage`.
- `schedule_mode = "worker"` instead adds roughly **$50 a month** for the always-on worker.

To stay at the minimum, you can skip the staging environment entirely (only apply prod).

## Custom domain (later)

Cloud Run domain mapping is not offered in every region. For a custom domain, put a global external Application Load Balancer with a serverless NEG in front of `jobspilot-web`, or use Firebase Hosting rewrites to the service. Then set `APP_BASE_URL` through `backend_env`.
