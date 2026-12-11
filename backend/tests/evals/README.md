# Evals

## Matching (`tests/evals/matching/`)

Checks that the match % means something: for each labelled (profile, job) case, would the
user want this job? The harness scores every case with the real scoring code and reports
precision and recall at the 60, 75 and 90 bars, a confusion table, and the cases it gets
wrong at the default 75 bar.

```bash
make eval-matching          # deterministic: no API keys, runs in CI (reported, never blocks)
make eval-matching FULL=1   # adds the live llm_assess adjustment (needs ANTHROPIC_API_KEY)
cd backend && uv run pytest -m llm_eval tests/evals   # same full mode, as a pytest run
```

Run it whenever scoring weights, `app/services/scoring.py` or `prompts/matching/assess.md`
change, and paste the table into the PR.

Hard filters (location, salary, work authorization, …) are **not** evaluated here. Every case
is a job that already passed the user's filters; filters have their own unit tests.

### The labelled set

`labelled.jsonl`, one case per line:

```json
{"id": "in-01", "profile": "ravi", "label": "good",
 "job": {"title": "...", "company": "...", "region": "India",
         "analysis": {"seniority": "senior", "min_years": 6,
                      "must_have_skills": [{"name": "Java", "canonical": "java"}],
                      "nice_to_have_skills": [], "domain": ["payments"]}}}
```

- `profile` names a fixture persona from `harness.load_profiles()` (today only `ravi`, the
  fictional Ravi Menon). Add a persona there when the set needs a different kind of user.
- `job.analysis` has the same shape as `JDAnalysis` (what the job analysis graph stores).
- `label` is `good` (the user would want it in their digest) or `bad`.
- `region` is informational (India / US / EU / Remote) so the set stays balanced.
- Companies are fictional. Never commit a real person's profile.

### Adding cases from real feedback later

Once digests go out, `feedback` holds the user's 👍 / 👎 ("Good fit" / "Not for me") per
match. To grow the set from it:

1. Export feedback with the job's stored `analysis` (not the raw description) for a user
   who agreed to it.
2. Map "Good fit" and "Applied" to `good`, "Not for me" to `bad`. Skip matches with no
   feedback: silence is not a label.
3. Replace the user's profile with a fictional persona that has the same skills, seniority
   and domains, and give the company a fictional name. No real names, emails or employers.
4. Append the cases with a new id prefix (e.g. `fb-001`) and run `make eval-matching`.
   A case the harness gets wrong is a calibration lead, not a reason to change its label.
