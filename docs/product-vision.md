# Product Vision: AI Job-Finding Agent

> Working name: **JobPilot** (placeholder)
> Status: Draft v0.2 (decisions added) · Owner: Imran · Date: 11 Dec 2026

---

## 1. Vision

**Every morning, a job seeker opens one email with a short list of roles that genuinely fit them, each with a clear "why it fits", and a tailored resume ready to send.**

The product turns job hunting from hours of searching, filtering and rewriting into a few minutes of reviewing and applying. The user tells us who they are once; the agent does the searching, scoring and tailoring on a schedule they choose.

**North-star promise:** *Save the job seeker at least 5 hours a week.*

---

## 2. The problem

Job seekers lose most of their time on work that a machine can do:

| Pain | What it looks like today | Time lost (typical) |
|---|---|---|
| Searching | Checking LinkedIn, Naukri, Indeed, company career pages, one by one | 1–2 h/day |
| Filtering noise | Reading JDs that turn out to be wrong seniority, wrong stack, wrong location, reposts, or ghost jobs | 30–60 min/day |
| Duplicates | Same job seen on 3 boards under slightly different titles | Hidden, but frustrating |
| Tailoring | Rewriting resume bullets and summary for every role to pass ATS keyword filters | 30–60 min per application |
| Tracking | Remembering what was applied to, when, and what happened | Spreadsheet chaos |

The result: people apply to fewer good-fit roles, or "spray and pray" with a generic resume and get low response rates.

---

## 3. Target users

**Primary (MVP): experienced individual contributors actively looking.**
Software engineers, data, product, design, and similar knowledge workers with 2–15 years of experience, who have a resume and a LinkedIn profile and are applying to 5–30 jobs a week.

**Secondary (later):**
- **Passive candidates** who are employed and want "only show me something exceptional" (high threshold, weekly digest).
- **Fresh graduates** with thin profiles (need more guidance and skill-gap advice, less strict matching).
- **Career switchers** (need transferable-skill matching, not literal keyword matching).
- **Recruiters / career coaches** managing many candidates (B2B, much later).

**Persona for MVP: "Ravi, Senior Backend Engineer, 7 yrs"**
Employed, wants to switch in 2–3 months, open to Bangalore/remote, Java/Go/Kafka. Has 20 minutes a day for job hunting. Hates rewriting his resume.

---

## 4. Core features (from the brief)

### 4.1 Profile ingestion
- **Resume upload**: PDF and DOCX. Parse into structured data (roles, dates, skills, achievements, education, certifications).
- **LinkedIn profile**:
  - **PDF export** (LinkedIn → "More" → "Save to PDF"). This is the recommended path: reliable, user-owned, no scraping.
  - **LinkedIn URL**: store it as a reference. Do *not* rely on scraping it (see Section 8). Offer "Sign in with LinkedIn" for basic identity fields only, and ask the user to upload the PDF for full content.
- **Manual edits**: the user can correct anything the parser got wrong. Parsing is never perfect; trust comes from letting them fix it.

### 4.2 Unified Profile Context
Merge resume + LinkedIn into one canonical **Profile Context**:
- Deduplicated experience timeline (resolve conflicts like different dates or titles; ask the user when unsure).
- Skills with **evidence** (where each skill was used, for how long, how recently).
- Seniority level, domain, industries.
- **Preferences** the documents don't capture, asked in a short onboarding: target titles, locations / remote, salary floor, company size, industries to avoid, visa / notice period.

> Opinion: preferences matter as much as the resume. A 90% skills match in the wrong city at half the salary is a 0% match. Treat preferences as **hard filters**, and the resume as the **scoring** signal.

### 4.3 Scheduled job digests by email
- User picks delivery time and timezone (e.g. 8:00 AM IST), and frequency (daily, weekdays only, weekly).
- The agent runs before the delivery time, so the email is ready on time.
- Email contains, per job: title, company, location, salary (if known), match %, top 3 reasons it fits, 1–2 gaps, posted date, apply link, and "tailored resume" link if enabled.
- One-click feedback buttons in the email: 👍 Good fit / 👎 Not for me / Applied.

### 4.4 Match threshold
- User sets a minimum match %: presets of 50 / 60 / 70 / 75 / 80 / 90, or a slider.
- Only jobs at or above the threshold are sent.
- Show the user a **preview** while they set it: "At 80% you would have received ~4 jobs/day last week; at 60%, ~25." This stops people picking 90% and then getting nothing.

### 4.5 Daily count
- User sets "max N jobs per digest" (e.g. 5, 10, 20).
- Rank by match score, then recency. If fewer than N pass the threshold, send fewer. **Never pad with bad matches** just to hit the count.
- If zero jobs pass for several days in a row, tell the user and suggest lowering the threshold or widening filters.

### 4.6 Tailored resume toggle
- Toggle: "Prepare a tailored resume for each recommended job."
- For each job, generate a version that reorders and rewrites bullets, adjusts the summary, and surfaces relevant keywords **from the user's real experience only**.
- Output: ATS-friendly PDF + DOCX, plus a short "what changed" diff.
- **Hard rule: never invent experience, skills, titles, dates or metrics.** Every bullet must trace back to the Profile Context. This is both an ethics line and a trust line: one fabricated claim found in an interview ruins the product for that user.

---

## 5. Additional ideas (recommended)

Ordered roughly by impact on "time saved".

### 5.1 Explainable match score (MVP)
A bare "78%" is not trusted. Break it down:
- Skills match (must-have vs nice-to-have from the JD)
- Seniority / years-of-experience fit
- Domain / industry fit
- Location / remote / salary fit (pass/fail from preferences)

Show "Why it fits" and "Gaps" in plain language. This is what makes users trust the threshold.

> Implementation note: use a hybrid score, not a single LLM opinion. Embedding similarity for recall, rule-based filters for hard constraints, and an LLM to extract JD requirements and score must-haves. LLM-only scores drift and are hard to calibrate across runs.

### 5.2 Feedback loop (MVP: capture; Phase 2: learn)
- 👍 / 👎 / Applied buttons in the email and app, with optional reason ("too junior", "wrong stack", "company I dislike").
- Use feedback to re-weight scoring and auto-add exclusions ("stop showing me crypto companies").
- This is the moat: the agent gets better for each user over time.

### 5.3 Deduplication and quality filtering (MVP)
- Dedupe the same job across sources (company + normalized title + location + JD similarity).
- Never show the same job twice unless it materially changed.
- Down-rank likely **ghost jobs / stale reposts** (posted > 30 days, reposted repeatedly) and obvious scams (no company, asks for payment, off-platform contact only).

### 5.4 Application tracker (Phase 2)
- Simple Kanban: Recommended → Saved → Applied → Interviewing → Offer / Rejected.
- "Applied" from the email moves the job automatically.
- Follow-up nudges ("You applied to X 7 days ago, consider a follow-up").

### 5.5 Cover letter and outreach drafts (Phase 2)
- Same toggle style as tailored resume: short cover letter per job.
- A short LinkedIn message draft to the hiring manager or recruiter. The **user** sends it; we never auto-message on their behalf.

### 5.6 Skill-gap insights (Phase 2)
- Weekly summary: "Kubernetes appears in 60% of jobs you liked and isn't on your profile." Turns the product into career guidance, not just a feed.

### 5.7 Instant alerts for top matches (Phase 2)
- Early applicants get more responses. For jobs above a very high score (e.g. 90%+), optionally notify right away instead of waiting for the daily digest.

### 5.8 Other channels (Phase 3)
- WhatsApp / Telegram / Slack digests, mobile app with swipe-to-triage.

### 5.9 Assisted apply (Phase 3, careful)
- Pre-fill application forms with the user's data; the user reviews and clicks submit.
- **No fully automatic mass-applying.** It hurts users' reputations with recruiters, violates many sites' terms, and turns us into a spam tool.

---

## 6. How it works (high level)

```
 Onboarding                     Scheduled run (per user, before delivery time)
 ----------                     ----------------------------------------------
 Resume PDF/DOCX ─┐             1. Fetch new jobs from sources (shared, cached pool)
 LinkedIn PDF ────┼─► Parser ─► 2. Hard-filter by preferences (location, salary, remote...)
 Preferences ─────┘     │       3. Score: embeddings + JD requirement extraction + LLM check
                        ▼       4. Dedupe, drop already-sent, drop below threshold
              Profile Context   5. Take top N, generate explanations
              (versioned)       6. If toggle on: generate tailored resumes
                                7. Send email digest, log everything for feedback
```

Design notes:
- **Fetch jobs once, score per user.** Pull jobs into a shared pool on a regular cadence; per-user runs only score and rank. This keeps cost sane as users grow.
- **Generate tailored resumes lazily if cost matters**: pre-generate for the top 3, and generate the rest on click. Revisit once real usage is known.
- **Version the Profile Context** so we can explain why a score changed after the user edits their profile.

---

## 7. Job sources

Where jobs come from is the hardest non-AI problem in this product. Plan for multiple sources from day one.

| Source type | Examples | Notes |
|---|---|---|
| Public ATS job-board APIs | Greenhouse, Lever, Ashby, Workable, SmartRecruiters | Public, structured, legal to consume. Excellent quality. Need a list of company boards to watch. |
| Job aggregator APIs | Adzuna, JSearch (RapidAPI), Jooble, Careerjet | Broad coverage, paid tiers, terms vary. Good MVP backbone. |
| Official partner programs | LinkedIn, Indeed, Naukri partner / publisher APIs | Restricted access, usually needs a partnership. Pursue later. |
| Company career pages | Direct crawling of careers pages | Respect robots.txt and terms. Higher maintenance. |
| User-submitted | User pastes a job URL / JD to score and tailor | Zero legal risk, and very useful on its own. |

> **Opinion:** don't make LinkedIn scraping the backbone of the product. Use LinkedIn as a *profile input* (via the user's own PDF export), and get *jobs* from APIs and ATS boards. Many LinkedIn jobs are also on the company's Greenhouse/Lever board anyway.

---

## 8. Legal, ToS and privacy

### 8.1 LinkedIn
- LinkedIn's User Agreement prohibits scraping and automated access, and LinkedIn actively enforces it (account bans, legal action; the hiQ v. LinkedIn case ultimately ended in LinkedIn's favour on contract grounds in 2022).
- Therefore:
  - **Profile:** use the user's own PDF export. The LinkedIn URL is just a stored link.
  - **Jobs:** do not scrape LinkedIn job listings, and **never** log in as the user to automate their LinkedIn account. That risks *their* account being restricted.
  - Linking out to a LinkedIn job page that a user found is fine.
- Get a short legal review before launch, especially for any source beyond official APIs. *(This is not legal advice; terms change, verify current terms before building.)*

### 8.2 Privacy and data protection
Resumes contain names, phone numbers, emails, addresses, employment history: this is personal data.
- Comply with **India's DPDP Act 2023**, and **GDPR** if serving EU users: clear consent, purpose limitation, right to export and delete.
- Encrypt at rest and in transit; restrict internal access.
- One-click "Delete my account and all data".
- If using third-party LLM APIs, use providers/settings with no training on customer data and minimal retention; say so in the privacy policy.
- Don't send unnecessary PII to the LLM (e.g. strip phone number and address before scoring; add them back only in the final resume).

### 8.3 Email deliverability
- Use a proper transactional email provider, SPF/DKIM/DMARC, one-click unsubscribe. A digest that lands in spam is a product that doesn't exist.

---

## 9. Success metrics

**North star:** *Hours saved per active user per week* (target: 5+), estimated from: searches avoided, jobs pre-filtered, resumes tailored.

| Area | Metric | MVP target (first 3 months) |
|---|---|---|
| Relevance | % of recommended jobs marked 👍 | ≥ 50% |
| Relevance | % of recommendations that lead to "Applied" | ≥ 15% |
| Engagement | Digest open rate | ≥ 50% |
| Engagement | Weekly active users / signed-up users | ≥ 40% |
| Tailoring | % of tailored resumes downloaded / used | ≥ 30% |
| Tailoring | Fabrication incidents reported | 0 |
| Outcome | Interview rate on applied jobs (self-reported) | Track; beat user's own baseline |
| Time | Median time from email open to "applied" | < 10 minutes |
| Onboarding | Time from sign-up to first digest scheduled | < 5 minutes |

Counter-metric: **unsubscribe rate** and **👎 rate**. More jobs is not better; better jobs is better.

---

## 10. Phased roadmap

### Phase 0: Validate (1–2 weeks)
- Run it for Imran as the first user: upload resume, run a script, send a digest. Add a few friends once it feels useful.
- Learn: is the match % trustworthy? What threshold do people actually pick? Do they use the tailored resume?

### Phase 1: MVP as a personal tool (4–6 weeks)
- Resume + LinkedIn PDF upload, parsing, editable Profile Context, preferences
- 2–3 job sources (one aggregator API + Greenhouse/Lever boards)
- Hybrid match scoring with explanation
- Threshold, daily count, delivery time, timezone
- Daily email digest with 👍/👎/Applied
- Tailored resume toggle (top N, PDF/DOCX, "what changed")
- Dedupe, already-sent memory, data deletion

### Phase 2: Retention (next 6–8 weeks)
- Feedback-driven re-ranking
- Application tracker
- Cover letters and outreach drafts
- Skill-gap weekly insights
- Instant alerts for very high matches
- Threshold preview ("you'd get ~X jobs/day")

### Phase 3: Turn into SaaS and monetise (only if it works for Imran)
- Multi-user onboarding, billing, freemium limits
- Multiple profiles per user (e.g. Backend and Engineering Manager tracks)
- More sources and partnerships; WhatsApp / mobile
- Assisted apply (user always clicks submit)
- Pricing: free tier (e.g. 5 jobs/day, no tailoring) → paid tier (more jobs, tailored resumes, cover letters, instant alerts). Tailoring is the clear paid feature: it costs the most and saves the most time.

---

## 11. Out of scope (for now)
- Fully automated mass applying
- Logging in to users' LinkedIn or job-board accounts
- Scraping LinkedIn
- Recruiter-side product
- Salary negotiation / interview prep (possible later add-ons)

---

## 12. Risks and open questions

| Risk / question | Why it matters | Mitigation / next step |
|---|---|---|
| Job source coverage | If the feed is thin, nothing else matters. Covering India, US/EU and remote at once makes this harder | Pick sources with global reach; measure coverage per region against what Imran finds manually, and add regional sources where gaps show |
| Match % not trusted | Users set threshold, get bad jobs, churn | Explainable scores, calibration on labelled data, threshold preview |
| LLM hallucination in tailored resumes | Fabricated claims harm the user | Grounding: every bullet must cite a Profile Context source; automated check before output |
| LLM cost per user | Tailoring N resumes daily per user adds up | Shared job pool, cache JD analysis, lazy tailoring, cheaper models for extraction |
| Legal / ToS | Scraping can lead to bans or lawsuits | Official APIs and ATS boards only; legal review |
| Email deliverability | Digest in spam = invisible product | Proper provider, authentication, low complaint rate |
| Parsing quality | Bad parse → bad matches | Editable profile, confidence flags, ask user to confirm |

### Decisions (11 Dec 2026)

| # | Question | Decision | What it means for the build |
|---|---|---|---|
| 1 | Which market first? | **All: India, remote-global, US/EU** | Sources must cover all three from the start: one global aggregator API plus Greenhouse/Lever/Ashby boards. Location, timezone, currency and work-authorization become key preference filters. Salary is shown in the posting's currency. |
| 2 | Which roles first? | **Open, assumed tech roles for MVP** | Scoring, skill taxonomy and resume templates are tuned for tech first. Revisit after Phase 0. |
| 3 | Personal tool or SaaS? | **Personal tool first, SaaS later if it works** | Phase 0/1 are built for one user (Imran). Keep the data model multi-user so SaaS needs no rewrite, but skip billing, admin and onboarding polish until then. |
| 4 | Pricing at launch? | **Freemium** (when it becomes SaaS) | Free: limited jobs/day, no tailoring. Paid: more jobs, tailored resumes, cover letters, instant alerts. Track LLM cost per user from day one to set limits. |
| 5 | Multiple profiles per user? | **One profile** for now | One Profile Context per user. Multiple tracks (e.g. Backend vs Engineering Manager) move to the later backlog. |

**Still open:** confirm role scope (Q2).

---

## 13. One-line summary

**Tell us who you are once; every day we bring you the few jobs worth your time, explain why, and hand you a resume ready to send.**
