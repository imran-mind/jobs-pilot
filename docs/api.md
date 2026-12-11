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
| GET | `/me` | `{id, email, name, timezone, onboarding_step, agent: {status, paused_until, next_digest_at}}`. `next_digest_at` = next delivery (UTC), null when paused or draft. |
| PATCH | `/me` | `{name?, timezone?}`. A timezone change reschedules the digest. |
| GET | `/me/export` | Streamed JSON download (`Content-Disposition: attachment; filename="jobpilot-export-YYYY-MM-DD.json"`): `exported_at`, `user`, `documents` (metadata), `profile`, `profile_versions`, `preferences`, `matches` (each with its `job`), `tailored_resumes` (contents), `feedback`, `digests`, `agent_runs`, `submitted_jobs`. Embeddings, token hashes and file ids are left out. |
| DELETE | `/me` | Deletes everything (see data-model §Data deletion), unschedules digests, deletes every session and clears the cookie. `204`. |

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
| POST | `/agent/run-now` | Dev/personal convenience: run today's digest now (user's local date). `202 {run_id}`. Same entrypoint as the schedule, so a second run that day ends with `output_ref.status = "already_done"` and sends nothing. `409 agent_not_active` for a draft agent. |

### Matches and jobs
| Method | Path | Notes |
|---|---|---|
| GET | `/matches?date=today\|YYYY-MM-DD&status=…&min_score=&cursor=&limit=` | Best first (score desc). `{items: [{id, score, job: {id, title, company, location, work_mode, salary, posted_at, apply_url, source}, why_fits, gaps, status, has_tailored_resume, created_at}], next_cursor, jobs_checked}`. `date` is the user's local day the match was created. Repeat `status` to match any of several. `jobs_checked` (for "Out of N new jobs checked overnight") comes from the latest digest, else the latest matching run. |
| GET | `/matches/{id}` | Card fields plus `job.{url, description_text, company_info}`, `breakdown`, `requirements`, `filters`, `filter_notes`, `profile_version`, `tailored_resume: {status, changes}?`, `feedback: [kind]`. |
| POST | `/matches/{id}/status` | `{status: "saved"\|"applied"\|"interviewing"\|"offer"\|"rejected"\|"dismissed"\|"new"}` → the card. `"new"` undoes a status (back to `sent` if the match went out in a digest). The first move to `applied` stamps `applied_at`. |
| GET | `/matches/tracker` | Application tracker (S67): `{columns: [{id, label, move_to, items: [card + applied_at, nudge]}], nudges}`. Columns: recommended (new/sent), saved, applied, interviewing, offer, rejected; dismissed jobs are off the board. `nudge` is set 7 days after `applied_at` while the card is still in Applied. |
| POST | `/matches/{id}/nudge/dismiss` | Hide the follow-up nudge for this application. `204`. |
| GET | `/matches/stats?range=week` | Last 7 days: `{range, sent, applied, good_fit, tailored, est_hours_saved}`; `est_hours_saved = (sent × 8 + tailored × 25) / 60` minutes (settings `minutes_saved_per_*`). |
| POST | `/jobs/submit` | `{url?, description_text?, title?, company?}` (URL or text required). Creates a `user_submitted` job (`submitted_by`) and starts the `score_job` run. `202 {run_id, job_id}`; the run's `output_ref.match_id` is the match to open. Scored whatever the match bar; failing hard filters are kept and reported (`filters.<name> = "fail"`), and such matches never go in a digest. A URL is fetched once (10 s, 2 MB, public addresses only; schema.org `JobPosting` JSON-LD first, else page text). LinkedIn URLs are never fetched: `422 paste_description_required` (also when the page has no usable description or can't load). `409 profile_required` without a profile. |

### Tailored resumes
| Method | Path | Notes |
|---|---|---|
| POST | `/matches/{id}/tailored-resume` | Generate on demand. `202` with `{status: "pending", run_id, …}` when a run starts; `200` with the existing resume when it is ready (or `fallback`) for the current profile version, or already being generated. A failed run or an older profile version starts a new run. `409 profile_required` without a profile. |
| GET | `/matches/{id}/tailored-resume` | `{status: "pending"\|"ready"\|"fallback"\|"failed", run_id, profile_version, content: TailoredResume, changes: [{what, source, source_ids}], grounding: {passed, attempts}, formats: ["pdf","docx"], error}`. `fallback` = no grounded rewrite passed, so this is the original resume reordered only. 404 before the first POST. |
| GET | `/matches/{id}/tailored-resume/file?format=pdf\|docx` | File download (`Content-Disposition: attachment`). `409 resume_not_ready` while pending or failed. |

### Outreach drafts (S68)
| Method | Path | Notes |
|---|---|---|
| POST | `/matches/{id}/outreach` | Draft a cover letter and a LinkedIn note. `409 outreach_disabled` unless `preferences.outreach_drafts_enabled`; `409 profile_required` without a profile. `202` with `{status: "pending", run_id, …}` when a run starts; `200` when a draft for the current profile is ready or in progress. A failed draft or an older profile version starts a new run. Rate limit `outreach`. |
| GET | `/matches/{id}/outreach` | `{status: "pending"\|"ready"\|"failed", run_id, profile_version, cover_letter, linkedin_message, message_chars, sources: [SourcedLine], error}`. `failed` has no text: nothing that failed grounding is ever shown. 404 before the first POST. Nothing is ever sent from here; the web app offers Copy only. |

### Feedback
| Method | Path | Notes |
|---|---|---|
| POST | `/feedback` | `{match_id, kind, reason?, note?}` → `201 {id, match_id, kind, reason, note, created}`. Idempotent per (match, kind): a repeat updates reason/note and returns `created: false`. `applied` also marks the match applied. |
| GET | `/feedback/email?token=` | *public*, signed (good_fit / not_for_me / applied for one match, 14 days). Records feedback (channel `email`), `303` to `/feedback/thanks?kind=<kind>&token=…`; bad or expired links go to `?kind=invalid` / `?kind=expired`. |
| POST | `/feedback/email/reason` | *public*. `{token, reason}` with a `not_for_me` token: adds the reason from the thanks page. `204`. |
| GET | `/email/unsubscribe?token=` | *public*, signed. `unsubscribe` token pauses digests until resumed; `pause_week` token pauses 7 days. `303` to `/feedback/thanks?kind=unsubscribed\|paused`. |
| POST | `/email/unsubscribe?token=` | *public*, RFC 8058 one-click (`List-Unsubscribe-Post`). No Origin check. `200 {status}`. |

### Learning from feedback (S66)
| Method | Path | Notes |
|---|---|---|
| GET | `/learning` | `LearningOut { active, feedback_used, min_feedback, weights, defaults, deltas, explanations[] }`. Weights are the defaults until `active`. |
| DELETE | `/learning` | Reset to default weights (feedback is kept). `204`. |
| GET | `/suggestions?status=pending` | `SuggestionOut[] { id, kind: "exclude_company"\|"exclude_industry", value, evidence, message, status }`, newest first. `status` = `pending` (default) / `accepted` / `dismissed`. |
| POST | `/suggestions/{id}/accept` | Adds the value to `preferences.excluded_companies` / `excluded_industries` (a hard filter from the next run). |
| POST | `/suggestions/{id}/dismiss` | Never suggested again. |

Every `POST /feedback` (and email feedback link) refreshes the user's learned weights and suggestions.

### Digests
| Method | Path | Notes |
|---|---|---|
| GET | `/digests?cursor=&limit=` | Newest first: `{items: [{id, digest_date, status: "pending"\|"sent"\|"skipped_empty"\|"failed", sent_at, match_count, jobs_checked, threshold}], next_cursor}`. `match_count` is 0 unless sent. |
| GET | `/digests/{id}` | The same fields plus `matches`: the match cards that were in the email, in email order. 404 for another user's digest. |

### Agent runs
| Method | Path | Notes |
|---|---|---|
| GET | `/agent-runs/{id}` | `{id, graph, status, error?, stats, needs_input?: {...}}` |

### Insights (S69)
| Method | Path | Notes |
|---|---|---|
| GET | `/insights/skill-gaps` | This week's skill gaps: `{week_start, jobs_considered, min_jobs, gaps: [{skill, canonical, count, share, message}]}`. Jobs considered = applied, latest thumbs "good fit", or tracked as saved/applied/interviewing/offer. A gap is in ≥2 and ≥30% of those jobs and on no profile skill list; top 3. Empty below `min_jobs` (3). Computed once per local week (Monday) and stored; until the user has `min_jobs` liked jobs it is recomputed on each read, so a new user doesn't wait a week. The Monday digest shows the same lines. |

### Usage
| Method | Path | Notes |
|---|---|---|
| GET | `/usage?range=month` | This user's LLM usage since the start of their current month (in their timezone). `UsageOut { range, since, calls, input_tokens, output_tokens, cost_usd, by_graph: [{ graph, calls, input_tokens, output_tokens, cost_usd, models: [{ model, ... }] }] }`, most expensive first; calls with no graph count as `other`. Only `month` for now (422 otherwise). Operators: `python -m app.cli usage report --days 30` covers all users. |
