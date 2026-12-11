# Runbook: Phase 0 (Imran as the first user)

Goal of Phase 0 (`docs/product-vision.md` §10): run JobPilot for real for one person, then answer three questions. **Is the match % trustworthy? What threshold feels right? Are the tailored resumes good enough to send?**

Do this on the deployed staging environment (`docs/deployment.md`) or locally with real keys. Commands are `python -m app.cli …`: locally `cd backend && uv run python -m app.cli …`, on Cloud Run as a job, or `docker compose -f docker-compose.prod.yml run --rm api cli …`.

## 1. Set keys and check the environment

1. Fill in the secrets from `docs/hosting.md` §3: `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`, `RESEND_API_KEY` (production) and the three app secrets, `FILE_ENCRYPTION_KEY`, and `ALLOWED_EMAILS` with your own address. Set `FAKE_LLM=0`.
2. Create indexes: `cli db-init`.
3. Run the doctor until it says **All good** (warnings are fine if you understand them):
   ```bash
   python -m app.cli doctor
   ```
   Every problem prints its fix. It exits non-zero while anything is failing.

## 2. Seed company boards

```bash
python -m app.cli boards import     # the curated Greenhouse / Lever / Ashby list
python -m app.cli boards check      # drops tokens that no longer answer
python -m app.cli boards add greenhouse <token> --company "Name"   # companies you care about
python -m app.cli run-ingest        # first ingestion now, instead of waiting for the worker
```

The `run-ingest` output shows how many jobs each source returned. Expect a few hundred to a few thousand.

## 3. Use it like a user

1. **Sign in** at the web URL with your email and the 6-digit code.
2. **Upload** your real resume and LinkedIn PDF export (Profile → Save as PDF on LinkedIn). They are encrypted at rest; delete them any time in Settings.
3. **Review the profile.** Fix anything wrong. Everything downstream trusts this.
4. **Set preferences:** locations and work mode, salary floor, work authorization, excluded industries. These are hard filters. Start the match bar at **75%** and up to **5** jobs a day; turn tailored resumes on.
5. **Run today's digest now** instead of waiting for the morning:
   ```bash
   python -m app.cli run-digest --user you@example.com
   ```
   It is idempotent per day. To try again the same day, pass another date: `--date 2026-12-12`.
6. **Read the email** (Resend in production, Mailpit at http://localhost:8025 locally), then open each job in the app.
7. **Record feedback** on every job: 👍 / 👎 with a reason / Applied. This is the data Phase 2 re-ranking uses.

Repeat daily for 1–2 weeks. Change one thing at a time (threshold, preferences) so you can tell what helped.

## 4. What to look at

Keep a short daily note. For each digest:

**Match % trust**
- [ ] Would you have picked these jobs yourself? Count good / OK / wrong.
- [ ] Do the "why it fits" reasons match the job description, and are the gaps real?
- [ ] Any job that broke a hard filter (wrong location, below salary floor, excluded industry)? That is a bug: note the match and run `cli runs show <run_id>`.
- [ ] Good jobs you found elsewhere that the agent missed: paste them in the app (Paste a job) and compare its score with your judgement.

**Threshold**
- [ ] How many jobs a day reach the bar? Zero for days, or too many to read?
- [ ] Where does quality drop off: 70? 80? Note the score of the worst job you'd still want.
- [ ] Is the threshold preview on the Preferences page close to what actually arrives?

**Tailored resumes**
- [ ] Open "What changed": is every change true and traceable to your profile? Anything invented is a rule 1 bug: stop and report it with the run id.
- [ ] Would you send it as is? If not, what did you change by hand?
- [ ] PDF and DOCX both open and look right.

**Cost and reliability**
- [ ] Settings shows "This month: $X.XX in AI usage". Operators: `cli usage report --days 7`.
- [ ] The email arrived at your delivery time, in the inbox (not spam), with working links.
- [ ] Anything odd: `cli runs show <run_id>` prints the run's steps, stats, errors and each LLM call. With `LANGSMITH_TRACING=true` you also get full traces (user ids hashed).

## 5. When Phase 0 is done

Write down the answers to the three questions, the threshold you settled on, and the top 3 annoyances. That decides whether to invite a few friends (add them to `ALLOWED_EMAILS`) and what goes first in Phase 2.
