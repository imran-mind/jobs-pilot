# Backlog

GitHub issues are the source of truth (labels `type:epic`, `type:story`, `epic:*`, `area:*`, `phase:*`, `size:*`). This page maps story IDs (used inside issue text) to issue numbers, in a valid build order: every story comes after its dependencies.

Build one at a time with `/implement-story <issue>`.

## Epics

| Epic | Issue | Phase |
|---|---|---|
| E1 Foundation and developer experience | #1 | 1 |
| E2 Sign-in and account | #2 | 1 |
| E3 Profile ingestion and Profile Context | #3 | 1 |
| E4 Preferences and onboarding | #4 | 1 |
| E5 Job ingestion (shared job pool) | #5 | 1 |
| E6 Matching and explainable scoring | #6 | 1 |
| E7 Tailored resumes (grounded, never fabricated) | #7 | 1 |
| E8 Daily email digest and delivery | #8 | 1 |
| E9 Web app (matches, job detail, digests, settings) | #9 | 1 |
| E10 Security, privacy, observability and deployment | #10 | 1 |
| E11 Phase 2 retention features | #11 | 2 |

## Stories in build order

| # | Story | Issue | Epic | Size | Depends on |
|---|---|---|---|---|---|
| 1 | S01 Monorepo skeleton, docker compose and Makefile | #12 | E1 | S | – |
| 2 | S02 Backend scaffold (FastAPI, settings, logging, errors, health) | #13 | E1 | M | S01 (#12) |
| 3 | S03 MongoDB connection, repositories base, indexes and test fixtures | #14 | E1 | M | S02 (#13) |
| 4 | S04 Frontend scaffold (Next.js, Tailwind, shadcn, app shell, API proxy) | #15 | E1 | M | S01 (#12) |
| 5 | S05 OpenAPI to TypeScript types and typed API client | #16 | E1 | S | S02 (#13), S04 (#15) |
| 6 | S06 GitHub Actions CI (lint, types, unit, integration, types drift) | #17 | E1 | S | S03 (#14), S05 (#16) |
| 7 | S07 Playwright e2e harness with seeded stack and test login | #18 | E1 | M | S06 (#17) |
| 8 | S08 LLM layer – model factory, fake models, usage tracking, PII scrubber, prompt loader | #19 | E1 | M | S03 (#14) |
| 9 | S09 Agent run infrastructure (agent_runs, runner, Mongo checkpointer, run status API) | #20 | E1 | M | S08 (#19) |
| 10 | S10 Email sending service (Mailpit dev, Resend prod) | #21 | E1 | S | S02 (#13) |
| 11 | S11 Users, sessions and email OTP sign-in (with allowlist) | #22 | E2 | M | S09 (#20), S10 (#21) |
| 12 | ~~S12 Google OAuth sign-in~~ (dropped: sign-in is email OTP only) | #23 | E2 | – | – |
| 13 | S13 Sign-in page and route protection | #24 | E2 | S | S07 (#18), S11 (#22) |
| 14 | S14 Document upload API (resume, LinkedIn PDF, LinkedIn URL) | #25 | E3 | M | S11 (#22) |
| 15 | S15 Text extraction from PDF and DOCX (incl. LinkedIn PDF sections) | #26 | E3 | M | S03 (#14) |
| 16 | S16 Structured extraction node (resume / LinkedIn text to ParsedDocument) | #27 | E3 | M | S08 (#19), S15 (#26) |
| 17 | S17 Skills taxonomy and skill evidence computation | #28 | E3 | S | S02 (#13) |
| 18 | S18 Merge sources and detect conflicts | #29 | E3 | M | S16 (#27), S17 (#28) |
| 19 | S19 Profile repository and versioning | #30 | E3 | S | S08 (#19), S03 (#14) |
| 20 | S20 Profile ingestion graph with conflict interrupt | #31 | E3 | M | S09 (#20), S18 (#29), S19 (#30), S14 (#25) |
| 21 | S21 Profile read and edit API | #32 | E3 | M | S20 (#31) |
| 22 | S22 Upload screen (onboarding step 1) | #33 | E3 | M | S13 (#24), S20 (#31) |
| 23 | S24 Preferences model and API | #34 | E4 | M | S11 (#22), S19 (#30) |
| 24 | S26 Agent activation, pause and resume | #35 | E4 | S | S24 (#34) |
| 25 | S23 Review profile screen (conflicts, experience, skills) | #36 | E3 | L | S22 (#33), S21 (#32), S26 (#35) |
| 26 | S25 Preferences screen (onboarding step 3) | #37 | E4 | L | S23 (#36), S24 (#34) |
| 27 | S28 Job model, normalizer and source connector interface | #38 | E5 | M | S03 (#14) |
| 28 | S33 JD analysis graph (requirements extraction, cached) | #39 | E5 | M | S08 (#19), S17 (#28), S28 (#38) |
| 29 | S39 Deterministic scoring components | #40 | E6 | M | S17 (#28), S33 (#39) |
| 30 | S27 Threshold preview ("you'd get ~N jobs a day") | #41 | E4 | S | S25 (#37), S39 (#40) |
| 31 | S29 Adzuna connector (India, US, UK and EU countries) | #42 | E5 | M | S28 (#38) |
| 32 | S30 Greenhouse, Lever and Ashby board connectors + company_boards registry | #43 | E5 | M | S28 (#38) |
| 33 | S31 Cross-source dedupe and repost detection | #44 | E5 | S | S28 (#38) |
| 34 | S32 Quality flags (stale, ghost and scam heuristics) | #45 | E5 | S | S28 (#38) |
| 35 | S34 Job embeddings and vector search index | #46 | E5 | S | S33 (#39), S03 (#14) |
| 36 | S35 Worker process and scheduled ingestion job | #47 | E5 | M | S29 (#42), S30 (#43), S31 (#44), S32 (#45), S34 (#46), S09 (#20) |
| 37 | S37 Hard filters from preferences | #48 | E6 | M | S24 (#34), S28 (#38) |
| 38 | S38 Candidate retrieval (vector + title recall, exclude already sent) | #49 | E6 | S | S34 (#46), S19 (#30) |
| 39 | S40 LLM assessment node (must-have check, why it fits, gaps) | #50 | E6 | M | S39 (#40), S08 (#19) |
| 40 | S41 Ranking and cap (never pad) | #51 | E6 | S | S39 (#40) |
| 41 | S42 Matching graph and persisted matches | #52 | E6 | M | S37 (#48), S38 (#49), S40 (#50), S41 (#51), S09 (#20) |
| 42 | S36 Score a job I found (paste URL or JD) – backend | #53 | E5 | M | S33 (#39), S34 (#46), S42 (#52) |
| 43 | S43 Matching calibration eval harness | #54 | E6 | S | S42 (#52) |
| 44 | S44 Tailoring rewrite node with source citations | #55 | E7 | M | S21 (#32), S33 (#39), S08 (#19) |
| 45 | S45 Grounding verifier (never fabricate) | #56 | E7 | M | S44 (#55) |
| 46 | S46 Resume rendering (ATS-friendly PDF and DOCX) | #57 | E7 | M | S44 (#55), S03 (#14) |
| 47 | S47 Tailoring graph, what-changed diff and API | #58 | E7 | M | S45 (#56), S46 (#57), S42 (#52), S09 (#20) |
| 48 | S48 Per-user digest scheduling (time, timezone, frequency) | #59 | E8 | M | S26 (#35), S35 (#47) |
| 49 | S49 Digest email template (HTML + text) | #60 | E8 | M | S10 (#21) |
| 50 | S53 Matches, feedback and stats API | #61 | E9 | M | S42 (#52), S11 (#22) |
| 51 | S50 Signed email links (feedback, unsubscribe, pause) | #62 | E8 | S | S11 (#22), S53 (#61) |
| 52 | S51 Digest graph (match → tailor top K → compose → send), idempotent | #63 | E8 | L | S42 (#52), S47 (#58), S48 (#59), S49 (#60), S50 (#62) |
| 53 | S52 Empty-streak nudge and deliverability setup | #64 | E8 | S | S51 (#63) |
| 54 | S54 Today's matches dashboard with show/hide job and company details | #65 | E9 | L | S53 (#61), S13 (#24) |
| 55 | S55 Job detail page with tailored resume panel | #66 | E9 | L | S54 (#65), S47 (#58) |
| 56 | S56 Paste a job I found (UI) | #67 | E9 | S | S36 (#53), S55 (#66) |
| 57 | S57 Digest history page | #68 | E9 | S | S51 (#63), S54 (#65) |
| 58 | S59 Export my data and delete account (backend) | #69 | E2 | M | S51 (#63), S47 (#58) |
| 59 | S58 Settings page | #70 | E9 | M | S54 (#65), S59 (#69) |
| 60 | S60 Encrypt uploaded and generated files at rest | #71 | E10 | S | S14 (#25) |
| 61 | S61 Security hardening (rate limits, headers, upload safety) | #72 | E10 | S | S14 (#25), S36 (#53) |
| 62 | S62 LLM cost and usage visibility | #73 | E10 | S | S08 (#19), S58 (#70) |
| 63 | S63 Observability (structured logs, LangSmith tracing, run inspection) | #74 | E10 | S | S09 (#20) |
| 64 | S64 Dockerfiles, production compose and deployment guide | #75 | E10 | M | S51 (#63), S54 (#65) |
| 65 | S65 Phase 0 runbook – first real digest for Imran | #76 | E10 | S | S64 (#75) |
| 66 | S66 Feedback-driven re-ranking and auto exclusions | #77 | E11 | L | S53 (#61), S43 (#54) |
| 67 | S67 Application tracker (Kanban) | #78 | E11 | L | S54 (#65) |
| 68 | S68 Cover letter and outreach message drafts | #79 | E11 | M | S47 (#58) |
| 69 | S69 Weekly skill-gap insights | #80 | E11 | M | S51 (#63), S53 (#61) |
| 70 | S70 Instant alerts for very high matches | #81 | E11 | M | S51 (#63), S35 (#47) |
