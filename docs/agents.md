# Agent design (LangChain + LangGraph)

All agents live in `backend/app/agents/<graph_name>/` with this shape:

```
<graph_name>/
├── state.py     # TypedDict / Pydantic state for the graph
├── nodes.py     # one plain async function per node: (state, deps) -> partial state
├── graph.py     # build_graph(deps) -> CompiledStateGraph (wiring only, no logic)
├── schemas.py   # structured-output Pydantic models for LLM calls
└── __init__.py
```

Prompts are files in `backend/prompts/<graph_name>/<node>.md` with a version header (`<!-- prompt: matching.explain v2 -->`). The version is recorded in `llm_usage` and in outputs that depend on it.

## 1. Principles

1. **Deterministic first, LLM second.** Use code for anything rules can do (filters, dedupe, dates, years-of-experience, ranking). Use the LLM for language understanding (extraction, fuzzy matching, explanations, rewriting).
2. **Structured output always.** Every LLM call uses `model.with_structured_output(Schema)` with a Pydantic schema. No regex parsing of free text.
3. **Nodes are small and pure-ish.** A node takes state + injected deps (repos, model factory, clock) and returns a partial state update. This is what makes them unit-testable.
4. **Graphs are thin.** `graph.py` only wires nodes and edges. Conditional edges call named functions in `nodes.py` so they can be tested.
5. **Checkpoint long or interactive runs.** Use the MongoDB checkpointer for graphs that can interrupt (profile ingestion) or are long (digest). `thread_id = agent_run id`.
6. **Bounded loops.** Any retry/reflection loop has a max (default 2) and a safe fallback.
7. **Grounding over fluency.** For tailoring, a verifier must pass before output is saved (CLAUDE.md rule 1).
8. **Cost-aware.** Cache JD analysis per `content_hash`; use the `extraction` model for high-volume calls; only the `reasoning` model for explanations and tailoring.

## 2. LLM layer (`app/llm/`)

- `models.py`: `get_chat_model(role: Literal["extraction","reasoning"]) -> BaseChatModel` and `get_embeddings() -> Embeddings`. Reads model IDs from settings. When `FAKE_LLM=1`, returns fakes.
- `fakes.py`: a fake chat model that returns schema-valid structured outputs from fixtures keyed by `(prompt_id, input_hash)` or a default factory; a deterministic hash-based fake embedding (same text → same vector, similar tokens → closer vectors is not required).
- `usage.py`: a LangChain callback handler that writes to `llm_usage` with `user_id`, `run_id`, `graph`, `node` taken from `RunnableConfig` metadata. Every graph invocation passes `config={"metadata": {...}, "callbacks": [usage_handler]}`.
- `pii.py`: `scrub(text) -> (scrubbed, mapping)` replacing emails, phone numbers, street addresses and URLs with placeholders; `restore(text, mapping)`.
- `prompts.py`: loads prompt files and renders with Jinja2 (`StrictUndefined`).

Defaults (config, not code): `reasoning = claude-sonnet-5-5`, `extraction = claude-haiku-5-5`, temperature 0 for extraction/scoring, 0.3 for rewriting.

## 3. Profile ingestion graph (`profile_ingestion`)

Trigger: upload completes, or user clicks "Build my profile". Interactive (interrupt).

```
extract_text ─▶ extract_structured_resume ─┐
             └▶ extract_structured_linkedin ┴▶ merge_sources ─▶ compute_skill_evidence ─▶ detect_conflicts
                                                                                              │
                                                     ┌──────── has conflicts? ───────────────┤
                                                     ▼ yes                                    ▼ no
                                         await_user (interrupt) ─▶ apply_resolutions ─▶ embed_profile ─▶ save_version ─▶ END
```

- `extract_text`: PDF via `pdfplumber` (fallback `pypdf`), DOCX via `python-docx`. No LLM. Fails clearly on scanned PDFs (no text) with a user-facing message.
- `extract_structured_*`: `extraction` model → `ParsedDocument` schema (contact, experiences with bullets, education, certifications, skills). PII is allowed here (it is the user's own document being parsed) but the prompt says to copy text verbatim, not rephrase.
- `merge_sources`: deterministic matching of experiences by normalized company + overlapping dates; LLM fallback only for ambiguous pairs. Union of bullets (dedupe by similarity). Keeps `sources` on each item.
- `compute_skill_evidence`: canonicalize skills (`app/services/skills.py` taxonomy + aliases), compute `years_used`, `last_used`, `evidence` from experience date ranges. Pure code.
- `detect_conflicts`: titles/dates that differ between sources beyond tolerance → `conflicts[]`.
- `await_user`: `interrupt({"conflicts": [...]})`. Run status becomes `needs_input`. Resumed by `POST /api/v1/profile/conflicts/resolve` with `Command(resume=resolutions)`.
- `save_version`: writes `profiles` + `profile_versions`, increments version.

## 4. Job analysis (`job_analysis`)

Runs inside job ingestion for each new or changed job (`content_hash` not seen before).

`clean_description → analyze_jd (extraction model → JDAnalysis) → normalize_skills → embed_job → save`

- Batch with bounded concurrency (default 5) to respect rate limits.
- Skip if `analysis.schema_version` is current and `content_hash` unchanged.

## 5. Matching graph (`matching`)

Per user, per run. Not interactive.

```
load_context ─▶ retrieve_candidates ─▶ apply_hard_filters ─▶ score_deterministic ─▶ shortlist
     ─▶ llm_assess (must-haves + explanation, top M only) ─▶ finalize_scores ─▶ rank_and_cap ─▶ persist_matches ─▶ END
```

- `load_context`: profile (current version), preferences, IDs of jobs already sent/dismissed.
- `retrieve_candidates`: `$vectorSearch` on `jobs.embedding` with the profile embedding, filter `status=active`, `posted_at >= now-14d`, limit 300; union with title-keyword matches on `target_titles` so recall doesn't depend only on embeddings. Exclude already-sent.
- `apply_hard_filters` (pure functions in `app/services/filters.py`): location / work mode, salary floor (same currency only; unknown → pass with flag), work authorization (needs sponsorship + `visa_sponsorship == False` → fail), excluded industries/companies, quality (`is_suspected_scam` → fail; `is_stale` → down-rank, not fail).
- `score_deterministic` (pure, `app/services/scoring.py`):
  - `skills` 0–100: weighted coverage of must-have (weight 0.75) and nice-to-have (0.25) skills, using canonical names; recency bonus when `last_used` within 2 years.
  - `seniority` 0–100: distance between profile seniority/years and JD seniority/min_years.
  - `domain` 0–100: overlap of domains.
  - `semantic` 0–100: cosine similarity rescaled.
  - `base = 0.45*skills + 0.2*seniority + 0.15*domain + 0.2*semantic` (default weights in config). Once a user has enough feedback (≥6 usable ratings, ≥2 each way), `load_context` puts their learned weights in state instead (`app/services/learning.py`): a ridge fit of liked/passed on the four components gives target weights; each weight moves toward them by at most ±0.10, scaled by confidence (full at 30 ratings), and every change is explained in Settings. Location, salary and company reasons don't train weights; 'company' reasons produce exclusion suggestions the user confirms. `make eval-feedback` checks precision@75 before/after on `tests/evals/feedback/labelled.jsonl` (synthetic).
- `shortlist`: keep top M (default 25) by `base` that are within 15 points of the threshold or above.
- `llm_assess`: `reasoning` model with scrubbed profile summary + JD analysis → `Assessment {requirements: [{text, kind, status, evidence_ids}], why_fits: [≤3], gaps: [≤2], adjustment: int (-15..+10)}`. The LLM may only adjust, never set, the score. Evidence IDs must exist in the profile; invalid IDs are dropped.
- `finalize_scores`: `score = clamp(base + adjustment)`; stale jobs −10.
- `rank_and_cap`: keep `score >= threshold`, sort by score then `posted_at` desc, take `max_jobs_per_digest`. **Never pad.**
- `persist_matches`: upsert into `matches` with `profile_version` and breakdown.

**Paste-a-job (`score_job` graph, S36):** `analyze` (job analysis graph) → `embed` → `score` (the matching graph with `job_ids=[job]`). With `job_ids`, failing hard filters are kept and stored as `"fail"`, and the shortlist/threshold/cap steps are skipped, because the user asked about this exact job. Its `output_ref` is `{job_id, match_id}`. Retrieval for the daily run excludes `user_submitted` jobs, and the digest also drops any match with a `"fail"` filter.

Calibration: `tests/evals/matching/` holds a labelled set (job, profile, human label good/bad). `make eval-matching` reports precision/recall at the 60/75/90 bars and a confusion table (deterministic by default; `FULL=1` or `pytest -m llm_eval` adds the live LLM adjustment). Run it whenever weights or prompts change. See `backend/tests/evals/README.md`.

## 6. Tailoring graph (`tailoring`)

Per match. Triggered by the digest (top K) or on click.

```
load_inputs ─▶ select_evidence ─▶ rewrite ─▶ verify_grounding ──pass──▶ render_files ─▶ compute_diff ─▶ save ─▶ END
                                     ▲              │ fail (attempts < 2)
                                     └──────────────┘
                                                    │ fail (attempts == 2)
                                                    └──▶ fallback_untailored ─▶ render_files ─▶ …
```

- `select_evidence`: rank profile bullets/skills by relevance to the JD requirements (deterministic + embeddings).
- `rewrite`: `reasoning` model → `TailoredResume` where **every bullet and summary sentence has `source_ids`**. Allowed: reorder, rephrase, emphasise, drop, surface keywords that already appear in the cited source. Forbidden: new employers, titles, dates, skills, numbers.
- `verify_grounding` (code first, LLM second):
  1. Every `source_ids` entry exists in the profile version.
  2. Every number/percentage in a bullet appears in its cited sources.
  3. Every skill mentioned exists in `profile.skills`.
  4. Titles, companies, dates are copied exactly from the profile.
  5. LLM judge (`extraction` model) checks each bullet "is fully supported by the cited sources" → list of unsupported claims.
  Any failure → feed issues back to `rewrite` (max 2 attempts) → else `fallback_untailored` (status `fallback`, original resume reordered only).
- `render_files`: one HTML template → PDF (WeasyPrint) and DOCX (python-docx), single column, standard headings, no tables/images (ATS-friendly).
- `compute_diff`: list of human-readable changes with sources ("Moved Kafka experience to top — source: Flipkart role").

Implementation notes:
- Prompts: `tailoring/rewrite` (v1, `rewrite` role → reasoning model) and `tailoring/judge` (v1, `extraction` model). Both get PII-scrubbed text only.
- The LLM returns `RewriteOutput` (text + `source_ids` only); `app/services/tailoring.assemble` builds the stored resume and copies titles, companies, dates, education and certifications from the profile. Roles the draft skips keep their original bullets; roles it invents are never rendered and are reported as issues.
- Code checks live in `app/services/grounding.py`. Besides the four checks above, a skill named in a line must appear in the items it cites (or the cited role's skill list), which catches claims borrowed from a different bullet. The judge runs only when the code checks pass.
- `select_evidence` = 0.7 × keyword score (must-have skills, nice-to-haves, responsibility words) + 0.3 × embedding similarity. `tailor_max_attempts` (2) and `tailor_evidence_items` (12) are settings.
- The adversarial table in `tests/unit/services/test_grounding.py` must never shrink.

### 6a. Outreach drafts graph (`outreach`, S68)
`load_inputs → select_evidence (shared with tailoring) → draft → verify ─pass→ save`; on failure it retries up to `tailor_max_attempts`, then `give_up`.
- Prompt `outreach/draft` (v1, `rewrite` role) returns a cover letter (paragraphs of `SourcedLine`) and a LinkedIn note. Every sentence cites profile ids or `"job"`.
- `verify` reuses `grounding.check_line` for every sentence, adds length checks (note ≤ 300 characters, letter ≤ 250 words and ≥ 3 sentences), then runs the `tailoring/judge` prompt.
- There is no untailored fallback for a letter: `give_up` stores `failed` with no text, and the UI says so.
- Runs only when the user turned on `outreach_drafts_enabled`. We never send anything; the UI only copies to the clipboard (rule 3).

### 6b. Instant alerts (S70, no graph of its own)
After each scheduled ingestion, `app/services/instant_alerts.send_instant_alerts` runs the matching graph on that run's new jobs (`job_ids` with `paste=False`, so hard filters, the digest bar and the cap still apply) for each active user with `instant_alerts_enabled`. A match at or above max(`alert_threshold`, `match_threshold`) is claimed (`matches.claim_alert`: status `sent`, `alerted_at`) and emailed alone; at most 3 per local day, best first. A failed send releases the claim so the digest still carries the job. Alerts go out within minutes of ingestion, so the delay is bounded by `INGEST_INTERVAL_MINUTES`.

## 7. Digest graph (`digest`)

Per user per scheduled slot. Checkpointed.

`guard_idempotency → run_matching (subgraph) → check_empty_streak → tailor_top_k (fan-out, Send API) → compose_email → send_email → mark_sent → END`

- `guard_idempotency`: if a `digests` row with status `sent` exists for `(user_id, digest_date)`, stop.
- Empty result: status `skipped_empty`, no email; if 3 empty in a row, send a short "nothing cleared your bar" nudge with links to lower the threshold.
- `tailor_top_k`: only if `tailored_resumes_enabled`; others are generated lazily on click.
- `compose_email`: renders the digest template (see `docs/ui-guidelines.md` §Email) with signed feedback links.

Implementation notes:
- Entry point `app.agents.digest.graph.start_digest(runner, user_id, digest_date)` is shared by `POST /agent/run-now`, `app.cli run-digest --user` and the worker's `digest_tick`.
- `guard_idempotency` claims the `(user_id, digest_date)` row; anything but `pending` stops the run. `run_matching` keeps only `new`, unsent matches at or above the bar, capped at `max_jobs_per_digest` (rule 5 checked again).
- `plan_tailoring` → `tailor_one` fans out with `Send` for the top `tailor_top_k` when tailoring is on. A failed tailoring run marks that resume `failed` and never blocks the email; the link falls back to on-demand generation.
- Empty: digest `skipped_empty`, `users.empty_streak += 1`; at `empty_streak_nudge` (3) a nudge email goes out, at most once per 7 days. A sent digest resets the streak.
- Emails: `app/services/digest_email.py` + `app/templates/email/` (600 px tables, inline CSS, no images, text version with every link, `List-Unsubscribe` + `List-Unsubscribe-Post` headers). Preview: `uv run python -m app.cli email-preview digest --fixture ravi`.

Scheduling (`app/worker/scheduling.py`): each active user's next slot is stored on the user (`agent.next_run_at` = delivery − 45 min, computed with zoneinfo for daily / weekdays / weekly-Monday). Activate, resume, preferences and timezone changes reschedule from the API; pause clears it. The worker's `digest_tick` (every minute) resumes expired pauses, then claims due users with a compare-and-set that moves them to their next slot, so two workers never run the same digest. A run more than 6 h late (worker down) is skipped, not sent late. On start the worker reschedules everyone.

## 7a. Observability (S63)

- **Tracing (optional, off by default).** Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` (project: `LANGSMITH_PROJECT`, default `jobpilot`). `app/core/tracing.py` adds an explicit `LangChainTracer` to the graph callbacks; LangChain's env-driven tracer is always forced off, and the tracer's client replaces `user_id` in run metadata with `user_hash` (HMAC-SHA256 with `SIGNING_SECRET`, 16 hex chars). `run_id` and `graph` are sent as is. Prompts are already PII-stripped (rule 6).
- **`python -m app.cli runs show <run_id>`** prints the run's graph, status, last step, error, stats and every LLM call for that run in order (node, model, tokens, latency, cost) with the total.
- **Log redaction.** A structlog processor (`app/core/redact.py`) replaces email addresses with `[email]` and phone numbers (10–15 digits) with `[phone]` in every log event, nested values and exceptions included. IDs, hashes and ISO dates are left alone.

## 8. Testing agents

See `docs/testing.md` §Agents. In short: unit-test each node with fake deps; integration-test each compiled graph with `FAKE_LLM=1` and a real MongoDB; opt-in live evals for prompt quality.
