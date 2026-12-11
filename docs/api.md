# HTTP API contract

Base path: `/api/v1`. JSON only (except uploads and file downloads). The FastAPI OpenAPI schema (`/api/v1/openapi.json`) is the source of truth; this doc is the human map. Frontend types are generated from it (`make gen-types` → `frontend/src/lib/api/schema.d.ts`).

## Conventions

- Auth: httpOnly session cookie `jp_session`. Unauthenticated → `401`. Endpoints marked *public* need no session.
- Errors: `{"error": {"code": "snake_case_code", "message": "Human readable", "details": {...}}}` with a proper status code. Validation errors → `422` with `code: "validation_error"` and field details.
- IDs are strings. Datetimes are ISO 8601 UTC (`Z`). Local dates (digest_date) are `YYYY-MM-DD`.
- Pagination: `?cursor=<opaque>&limit=<n≤50>` → `{"items": [...], "next_cursor": "..." | null}`.
- Long operations return `202` with `{"run_id": "..."}`; poll `GET /agent-runs/{run_id}`.
- Mutations check `Origin` against `APP_BASE_URL`.

## Endpoints

### Health
| Method | Path | Notes |
|---|---|---|
| GET | `/health` | *public*. `{status, db: "ok"\|"down", version}` |

### Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/otp/request` | *public*. `{email}` → always `204` (no account enumeration). If the email is allowed, emails a 6-digit code valid for 10 min and replaces any earlier code. `429` `code: "otp_cooldown"` with `retry_after` within 60 s of the last request. |
| POST | `/auth/otp/verify` | *public*. `{email, code}` → `200 {next: "/onboarding/upload"\|"/matches"}` and sets the session cookie. Wrong code → `400 code: "otp_invalid"` with `attempts_left`; expired or too many attempts → `400 code: "otp_expired"` (request a new code). Creates the user on first sign-in. |
| POST | `/auth/sign-out` | Clears session. |
| GET | `/me` | `{id, email, name, timezone, onboarding_step, agent: {status, paused_until}}` |
| PATCH | `/me` | `{name?, timezone?}` |
| GET | `/me/export` | JSON download of all user data. |
| DELETE | `/me` | Deletes everything (see data-model §Data deletion). `204`. |

### Documents
| Method | Path | Notes |
|---|---|---|
| POST | `/documents` | `multipart/form-data`: `file`, `kind` (`resume`\|`linkedin_pdf`). `201` `{id, kind, filename, parse_status}`. 5 MB max, PDF/DOCX (LinkedIn: PDF only). Replaces previous doc of same kind. |
| GET | `/documents` | List active documents with `parse_summary`. |
| DELETE | `/documents/{id}` | |
| PUT | `/profile/linkedin-url` | `{url}`. Stored only; never fetched. |

### Profile
| Method | Path | Notes |
|---|---|---|
| POST | `/profile/build` | Starts profile ingestion graph. `202 {run_id}` |
| GET | `/profile` | Current Profile Context (with `conflicts`). While the ingestion run waits for answers, returns the draft with `status: "draft"` and `pending_run_id`; otherwise `status: "current"`. `404` if not built. |
| PATCH | `/profile` | Partial update of summary, headline, seniority, domains, name, location. Creates a new version. |
| POST/PATCH/DELETE | `/profile/experiences[/{exp_id}]` | Add / edit / remove a role. New version. |
| POST/PATCH/DELETE | `/profile/skills[/{skill_id}]` | Add / edit / remove a skill (`user_added: true`). New version. |
| POST | `/profile/conflicts/resolve` | `{resolutions: [{conflict_id, value}]}`. Resumes the run if waiting and returns `{run_id}` (poll it); otherwise saves a new version and returns `{version}`. |
| GET | `/profile/versions` | `[{version, created_at, change_summary}]` |

### Preferences and agent
| Method | Path | Notes |
|---|---|---|
| GET / PUT | `/preferences` | Full preferences object (`docs/data-model.md`). PUT validates and upserts. |
| GET | `/preferences/threshold-preview?threshold=75` | `{threshold, est_jobs_per_day, by_threshold: [{threshold, est_jobs_per_day}], basis}`. Deterministic scores (no LLM) of the last 7 days of jobs that pass the saved preferences' hard filters, cached 1 h per (user, profile version, preferences). `basis` is `"estimate"` today (stored matches only hold jobs above the current bar, so they can't estimate lower presets). `by_threshold` covers the presets 50/60/70/75/80/90 plus the requested bar. `409 profile_required` before a profile exists. |
| POST | `/agent/activate` | Sets agent `active`, schedules digests. Requires profile + preferences. |
| POST | `/agent/pause` | `{days?: int}` (null = until resumed). |
| POST | `/agent/resume` | |
| POST | `/agent/run-now` | Dev/personal convenience: run digest now. `202 {run_id}` |

### Matches and jobs
| Method | Path | Notes |
|---|---|---|
| GET | `/matches?date=today\|YYYY-MM-DD&status=&min_score=` | Paginated match cards: `{id, score, job: {title, company, location, work_mode, salary, posted_at, apply_url, source}, why_fits, gaps, status, has_tailored_resume}` |
| GET | `/matches/{id}` | Full detail incl. `breakdown`, `requirements`, `job.description_text`, `job.company_info`, `tailored_resume` summary. |
| POST | `/matches/{id}/status` | `{status: "saved"\|"applied"\|"dismissed"}` |
| GET | `/matches/stats?range=week` | `{sent, applied, good_fit, est_hours_saved}` for the sidebar. |
| POST | `/jobs/submit` | `{url?, description_text?, title?, company?}` → creates user-submitted job, scores it. `202 {run_id}`; result is a match. |

### Tailored resumes
| Method | Path | Notes |
|---|---|---|
| POST | `/matches/{id}/tailored-resume` | Generate on demand. `202` with `{status: "pending", run_id, …}` when a run starts; `200` with the existing resume when it is ready (or `fallback`) for the current profile version, or already being generated. A failed run or an older profile version starts a new run. `409 profile_required` without a profile. |
| GET | `/matches/{id}/tailored-resume` | `{status: "pending"\|"ready"\|"fallback"\|"failed", run_id, profile_version, content: TailoredResume, changes: [{what, source, source_ids}], grounding: {passed, attempts}, formats: ["pdf","docx"], error}`. `fallback` = no grounded rewrite passed, so this is the original resume reordered only. 404 before the first POST. |
| GET | `/matches/{id}/tailored-resume/file?format=pdf\|docx` | File download (`Content-Disposition: attachment`). `409 resume_not_ready` while pending or failed. |

### Feedback
| Method | Path | Notes |
|---|---|---|
| POST | `/feedback` | `{match_id, kind, reason?, note?}` |
| GET | `/feedback/email?token=` | *public*, signed. Records feedback, redirects to `/feedback/thanks`. |
| GET | `/email/unsubscribe?token=` and POST (RFC 8058 one-click) | *public*, signed. Pauses digests. |

### Digests
| Method | Path | Notes |
|---|---|---|
| GET | `/digests` | Paginated history: `{id, digest_date, status, sent_at, match_count, jobs_checked}` |
| GET | `/digests/{id}` | With match cards. |

### Agent runs
| Method | Path | Notes |
|---|---|---|
| GET | `/agent-runs/{id}` | `{id, graph, status, error?, stats, needs_input?: {...}}` |

### Usage
| Method | Path | Notes |
|---|---|---|
| GET | `/usage?range=month` | LLM cost summary per graph for the user. |
