import { http, HttpResponse } from "msw";

import { preferences } from "./fixtures";

/** Happy-path handlers for the "Ravi Menon" persona. Tests override per case. */
export const handlers = [
  http.get("*/api/v1/suggestions", () => HttpResponse.json([])),
  http.get("*/api/v1/learning", () =>
    HttpResponse.json({
      active: false,
      feedback_used: 0,
      min_feedback: 6,
      weights: { skills: 0.45, seniority: 0.2, domain: 0.15, semantic: 0.2 },
      defaults: { skills: 0.45, seniority: 0.2, domain: 0.15, semantic: 0.2 },
      deltas: { skills: 0, seniority: 0, domain: 0, semantic: 0 },
      explanations: [],
    }),
  ),
  http.get("*/api/v1/preferences", () => HttpResponse.json(preferences)),
  http.get("*/api/v1/matches/:id/outreach", () =>
    HttpResponse.json({ error: { code: "not_found", message: "Not found" } }, { status: 404 }),
  ),
  http.get("*/api/v1/insights/skill-gaps", () =>
    HttpResponse.json({ week_start: "2026-12-07", jobs_considered: 0, min_jobs: 3, gaps: [] }),
  ),
  http.get("*/api/v1/health", () =>
    HttpResponse.json({ status: "ok", db: "ok", version: "0.1.0" }),
  ),
  http.get("*/api/v1/preferences/threshold-preview", ({ request }) => {
    const t = Number(new URL(request.url).searchParams.get("threshold") ?? 75);
    const perDay = t >= 90 ? 0 : t >= 75 ? 2.4 : 12;
    return HttpResponse.json({
      threshold: t,
      est_jobs_per_day: perDay,
      by_threshold: [],
      basis: "estimate",
    });
  }),
];
