# Data model (MongoDB)

Database: `jobpilot` (configurable). All models are Pydantic v2 classes in `backend/app/models/`. Repositories in `backend/app/db/repositories/` are the only code that talks to collections.

## Conventions

- `_id`: `ObjectId`, exposed in the API as `id: str`.
- Every user-owned document has `user_id: ObjectId`, and **every** query on it filters by `user_id`.
- Timestamps: `created_at`, `updated_at` as timezone-aware UTC `datetime`. Convert to the user's timezone only at the edges (UI, email).
- Enums are stored as lowercase strings.
- Money: `{ "amount_min": int, "amount_max": int, "currency": "INR", "period": "year" }`. No currency conversion in MVP; filters compare in the posting's currency only when it matches the user's floor currency, otherwise the salary filter is "unknown" (not a fail).
- Soft deletes are not used. Delete is real delete (privacy).
- Indexes are declared in `backend/app/db/indexes.py` and applied at startup (idempotent). Vector indexes are created by `make db-init`.

## Collections

### `users`
| Field | Type | Notes |
|---|---|---|
| email | str | unique, lowercase |
| name | str? | |
| email_verified_at | datetime | set on first successful code sign-in |
| last_sign_in_at | datetime | |
| timezone | str | IANA, e.g. `Asia/Kolkata` |
| agent | {status: "draft"\|"active"\|"paused", paused_until: datetime?, activated_at, next_run_at: datetime?, next_digest_at: datetime?, next_digest_date: "YYYY-MM-DD"?} | `next_*` = the digest schedule (UTC run time = delivery − lead, UTC delivery time, local delivery date); null when not active |
| plan | "early_access" | placeholder for freemium later |
| onboarding_step | "upload"\|"profile"\|"preferences"\|"done" | |
| empty_streak | int | consecutive `skipped_empty` digests |
| last_nudge_at | datetime? | the "nothing cleared your bar" nudge goes out at most once per 7 days |

Indexes: `email` unique; `(agent.status, agent.next_run_at)` for the worker's due-digest query.

### `sessions`, `login_codes`
`sessions`: `{user_id, token_hash, expires_at, user_agent}`; TTL index on `expires_at`.
`login_codes`: `{email, code_hash (HMAC-SHA256), expires_at, attempts: int, used_at, requested_ip, created_at}`; at most one unused code per email (new request replaces it); TTL index on `expires_at`; index on `email`.
`login_requests`: `{email, ip, created_at}`, one row per code request; drives the resend cooldown and rate limits (30/h per IP, 6/h per email). Indexes on `(email, created_at)` and `(ip, created_at)`; TTL 24 h on `created_at`.

### `documents`
Uploaded source files. File bytes live in GridFS bucket `uploads` (encrypted).
| Field | Type | Notes |
|---|---|---|
| user_id | ObjectId | |
| kind | "resume"\|"linkedin_pdf" | one active per kind |
| filename, mime_type, size_bytes | | |
| gridfs_id | ObjectId | |
| sha256 | str | detect re-uploads of the same file |
| text | str? | extracted plain text (PII included; never sent raw to scoring prompts) |
| parse_status | "pending"\|"parsed"\|"failed" | |
| parse_summary | {roles: int, skills: int}? | shown on upload screen |

Plus `linkedin_url`: stored on `users.linkedin_url` (set by `PUT /profile/linkedin-url`, link only, never fetched) and copied into `profiles.contact.linkedin_url` when a profile is built.

Indexes: `(user_id, kind)`.

### `profiles` (current Profile Context, one per user) and `profile_versions`
`profiles` holds the latest version for fast reads; every save also appends an immutable copy to `profile_versions` with `version: int`.

```jsonc
{
  "user_id": ObjectId,
  "version": 3,
  "contact": { "name": "Ravi Menon", "email": "...", "phone": "...", "location": "Bangalore, IN", "linkedin_url": "..." },
  "headline": "Senior Backend Engineer",
  "summary": "...",
  "seniority": "senior",                 // intern|junior|mid|senior|staff|principal|manager|director
  "years_experience": 7.0,
  "domains": ["backend", "e-commerce", "payments"],
  "experiences": [{
    "id": "exp_1",                        // stable id, referenced by tailored resumes
    "company": "Flipkart", "title": "Senior Software Engineer",
    "start": "2022-03", "end": null, "location": "Bangalore",
    "bullets": [{ "id": "exp_1_b1", "text": "Built idempotent payment-status consumers on Kafka, cutting duplicate refunds by 38%" }],
    "skills": ["Java", "Kafka", "Kubernetes"],
    "sources": ["resume", "linkedin_pdf"]
  }],
  "education": [{ "id": "edu_1", "institution": "...", "degree": "...", "start": "...", "end": "..." }],
  "certifications": [{ "id": "cert_1", "name": "...", "issuer": "...", "date": "..." }],
  "skills": [{
    "id": "skill_java", "name": "Java", "canonical": "java",
    "years_used": 6.5, "last_used": "2026-12", "evidence": ["exp_1", "exp_2"], "user_added": false
  }],
  "conflicts": [{                          // open questions for the user; empty when resolved
    "id": "c_1", "field": "experiences.exp_1.title",
    "options": [{ "value": "SDE III", "source": "resume" }, { "value": "Senior Software Engineer", "source": "linkedin_pdf" }],
    "resolved_value": null
  }],
  "embedding": [/* float vector of the profile summary + skills */],
  "created_at": "...", "updated_at": "..."
}
```

Indexes: `profiles.user_id` unique; `profile_versions (user_id, version)` unique. Vector index `profile_embedding` is not needed (we query jobs by the profile vector).

### `preferences` (one per user)
| Field | Type | Notes |
|---|---|---|
| target_titles | list[str] | |
| locations | list[{label, city?, country_code?, kind: "city"\|"country"\|"remote_global"\|"remote_region", region?}] | |
| work_modes | list["onsite"\|"hybrid"\|"remote"] | |
| salary_floor | {amount: int, currency: "INR"\|"USD"\|"EUR"\|…, period: "year"}? | |
| company_sizes | list["1-50"\|"51-200"\|"201-1000"\|"1001-5000"\|"5000+"] | empty = any |
| excluded_industries | list[str] | |
| excluded_companies | list[str] | |
| work_authorization | list[{country_code, status: "citizen"\|"permit"\|"needs_sponsorship"}] | |
| notice_period_days | int? | informational |
| match_threshold | int 0–100 | default 75 |
| max_jobs_per_digest | int | 5 / 10 / 20, default 10 |
| delivery_time | "HH:MM" | local time, default 08:00 |
| frequency | "daily"\|"weekdays"\|"weekly" | weekly = Monday |
| tailored_resumes_enabled | bool | default true |
| tailor_top_k | int | default 3 pre-generated, rest on click |
| outreach_drafts_enabled | bool | default false; turns on cover letter + LinkedIn note drafts (S68) |
| instant_alerts_enabled | bool | default false; email very high matches right after ingestion (S70) |
| alert_threshold | int 80–100 | default 90; the effective bar is max(alert_threshold, match_threshold) |

Index: `user_id` unique.

### `jobs` (shared pool, not user-owned)
| Field | Type | Notes |
|---|---|---|
| source | "adzuna"\|"greenhouse"\|"lever"\|"ashby"\|"fixtures"\|"user_submitted" | `fixtures` only with `JOB_SOURCES=fixtures` (tests, e2e) |
| source_job_id | str | unique with source |
| url, apply_url | str | |
| title, title_normalized | str | |
| company, company_normalized | str | |
| company_info | {about?, size?, industry?, website?} | for "About company" panel |
| locations | list[{city?, region?, country_code?, raw}] | |
| work_mode | "onsite"\|"hybrid"\|"remote"\|"unknown" | |
| salary | Money? | |
| description_html, description_text | str | |
| posted_at, first_seen_at, last_seen_at | datetime | |
| content_hash | str | sha256 of normalized title+company+description |
| fingerprint | str | dedupe key (company + normalized title + location) |
| duplicate_of | ObjectId? | set when merged into a canonical job |
| repost_count | int | |
| quality | {is_stale: bool, is_suspected_scam: bool, reasons: list[str]} | |
| analysis | JDAnalysis? | see below; null until analyzed |
| embedding | list[float]? | |
| status | "active"\|"closed" | closed when not seen by its source for 7 days (`closed_at` set); a closed job seen again reopens and counts as a repost |
| submitted_by | ObjectId? | user_id for user-submitted jobs |

`JDAnalysis`: `{ schema_version, content_hash (of the job content it analysed; re-analysed when it differs), seniority, min_years, must_have_skills: [{name, canonical}], nice_to_have_skills: [...], domain: [...], responsibilities: [str], work_mode, visa_sponsorship: bool?, salary?: Money, model, analyzed_at }`.

Indexes: `(source, source_job_id)` unique; `fingerprint`; `content_hash`; `posted_at`; `status`. Vector index `jobs_embedding` on `embedding` with filter fields `status`, `posted_at`, `work_mode`.

### `company_boards`
ATS boards to poll. `{ provider: "greenhouse"|"lever"|"ashby", board_token: str, company: str, enabled: bool, regions: [..], last_polled_at, last_error }`. Index: `(provider, board_token)` unique.

### `worker_locks`, `scheduler_jobs`
`worker_locks`: `{_id: job name, owner, expires_at, acquired_at}`, a lease so only one worker runs a job (e.g. `ingest`) at a time; an expired lease can be taken over. `scheduler_jobs`: APScheduler's MongoDB job store (owned by APScheduler).

### `matches`
One per (user, job) that was scored and passed hard filters, or that the user pasted in to score (S36).
| Field | Type | Notes |
|---|---|---|
| user_id, job_id | ObjectId | unique together |
| profile_version | int | explain score changes after profile edits |
| score | int 0–100 | final |
| breakdown | {skills: int, seniority: int, domain: int, semantic: int, llm_adjustment: int, stale_penalty: int} | `score = clamp(base + llm_adjustment) - stale_penalty` |
| filters | {location: "pass"\|"unknown", salary: "pass"\|"unknown", work_auth: …} | hard fails are never stored as matches, except on a job the user pasted (`"fail"`, reported in the UI); those never go in a digest |
| filter_notes | {check: str} | why a filter passed as "unknown" (e.g. "salary not listed") |
| job_posted_at | datetime? | copied from the job so ranking ties sort newest first without a join |
| why_fits | list[str] (≤3) | plain language |
| gaps | list[str] (≤2) | |
| requirements | list[{text, kind: "must"\|"nice", status: "met"\|"partial"\|"missing", evidence_ids: [str]}] | for job detail |
| status | "new"\|"sent"\|"saved"\|"applied"\|"dismissed" | |
| sent_in_digest_id | ObjectId? | "never send twice" |
| run_id | ObjectId | |
| sent_at | datetime? | when it went out in a digest or an instant alert (weekly stats) |
| alerted_at | datetime? | sent on its own as an instant alert (S70); status becomes `sent`, so no digest repeats it; at most 3 per user per local day |
| status_changed_at | datetime? | last status change (weekly "applied" stat) |

Re-scoring a job updates its match only while `status` is "new"; once sent, saved, applied or dismissed the match is locked.

Indexes: `(user_id, job_id)` unique; `(user_id, status, score desc)`; `(user_id, created_at desc)`.

Tracker (S67): `status` also takes `interviewing`, `offer`, `rejected` (all "locked": never re-matched). `applied_at` is set the first time a match reaches `applied` (board, app or email link) and drives the 7-day follow-up nudge; `nudge_dismissed_at` hides it.

### `tailored_resumes`
`{ user_id, match_id, job_id, profile_version, status: "pending"|"ready"|"failed"|"fallback", content: TailoredResume, changes: [{what, source, source_ids}], grounding: {passed: bool, issues: [str], attempts: int}, files: {pdf_gridfs_id, docx_gridfs_id}, model, run_id, error }`.
`TailoredResume` = `{headline, summary: [SourcedLine], experiences: [{experience_id, title, company, start, end, location, bullets: [SourcedLine]}], skills: [str], education: [{source_id, institution, degree, start, end}], certifications: [{source_id, name, issuer, date}]}`, where `SourcedLine = {text, source_ids: [str] (≥1)}` and every id must exist in the profile version. Titles, companies, dates, education and certifications are copied from the profile by code; contact details are not stored here (added only when rendering). `grounding.issues` keeps the last verifier issues when the status is `fallback`. Files live in the encrypted GridFS bucket `resumes`; a re-generation deletes the old files. Index: `(user_id, match_id)` unique (makes on-demand generation idempotent).

### `outreach_drafts` (S68)
`{ user_id, match_id, job_id, profile_version, status: "pending"|"ready"|"failed", content: {cover_letter: [{sentences: [SourcedLine]}], linkedin_message: [SourcedLine]}, cover_letter: str, linkedin_message: str (≤300 chars), attempts, run_id, error }`. Source ids are profile item ids or `"job"` (a fact about the posting). `cover_letter` is rendered with the greeting and the user's name; a `failed` draft keeps no text. Index: `(user_id, match_id)` unique. User data (export + delete).

### `feedback`
`{ user_id, match_id, job_id, kind: "good_fit"|"not_for_me"|"applied", reason?: "too_junior"|"too_senior"|"wrong_stack"|"wrong_location"|"company"|"salary"|"other", note?: str, channel: "email"|"web", created_at }`. One row per `(user_id, match_id, kind)` (unique index): a repeated click or reused email link updates the row instead of adding one; "applied" also sets the match's status. Indexes: `(user_id, match_id)`, `(user_id, match_id, kind)` unique.

### `scoring_profiles` (one per user) and `suggestions` (S66)
`scoring_profiles`: `{ user_id, weights: {skills, seniority, domain, semantic}, deltas, explanations[], feedback_used, active }`, rebuilt after each piece of feedback. Unique index on `user_id`.
`suggestions`: `{ user_id, kind: "exclude_company"|"exclude_industry", value, key (normalised), evidence, message, status: "pending"|"accepted"|"dismissed", decided_at }`. Unique `(user_id, kind, key)` so a dismissed suggestion never comes back. Both are user data (export + delete).

### `skill_insights` (S69)
`{ user_id, week_start: "YYYY-MM-DD" (Monday, user's timezone), jobs_considered, gaps: [{skill, canonical, count, share, message}], computed_at }`. One per user per week: unique `(user_id, week_start)`. Written by the worker's hourly `insights_tick` or on first read; fixed for the week once `jobs_considered` ≥ 3, recomputed until then. User data (export + delete).

### `digests`
`{ user_id, digest_date (local date string), scheduled_for, sent_at, status: "pending"|"sent"|"skipped_empty"|"failed", match_ids: [..], jobs_checked: int, threshold, provider_message_id, run_id, error }`. The digest graph claims the row first; a row that is no longer `pending` stops any later run for that date. Index: `(user_id, digest_date)` unique (idempotency).

### `agent_runs`
Every graph execution. `{ user_id?, graph: "profile_ingestion"|"job_ingestion"|"matching"|"tailoring"|"digest", thread_id, status: "running"|"needs_input"|"succeeded"|"failed", input_ref, output_ref, error, started_at, finished_at, stats: {...} }`. Index: `(user_id, graph, started_at desc)`.

LangGraph checkpoints use the official MongoDB checkpointer in its own collections (`checkpoints`, `checkpoint_writes`); `thread_id = str(agent_run._id)`.

### `llm_usage`
`{ user_id?, run_id?, graph, node, model, input_tokens, output_tokens, cache_read_tokens, cost_usd, latency_ms, created_at }`. Index: `(user_id, created_at)`. TTL: none (needed for pricing decisions).

### `rate_limits`
Fixed-window counters. `{ _id: "<rule>:<key>:<window_start>", count, user_id?, expires_at }`. Indexes: TTL on `expires_at`; sparse `user_id` (so delete-account removes per-user counters).

## Data deletion

`DELETE /api/v1/me` removes, for that `user_id`: `users`, `sessions`, `documents` + GridFS files, `profiles`, `profile_versions`, `preferences`, `matches`, `tailored_resumes` + files (GridFS bucket `resumes`), `outreach_drafts`, `skill_insights`, `feedback`, `digests`, `agent_runs` + their checkpoints, `llm_usage` (or anonymise `user_id` to null), and `jobs` with `submitted_by = user_id`. It also removes GridFS chunks for the deleted files, LangGraph `checkpoints`/`checkpoint_writes` for the user's runs (`thread_id`), and `login_codes`/`login_requests` for the user's email. Both export and delete read the registry in `app/db/user_data.py`; a new user-owned collection must be added there. `tests/integration/digest/test_account_data.py` scans every collection after a delete and fails if anything still mentions the user, and a static test fails if a repository model or index with `user_id` is not registered.
