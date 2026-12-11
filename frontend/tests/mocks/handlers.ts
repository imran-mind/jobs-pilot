import { http, HttpResponse } from "msw";

/** Happy-path handlers for the "Ravi Menon" persona. Tests override per case. */
export const handlers = [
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
