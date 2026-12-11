import { http, HttpResponse } from "msw";

/** Happy-path handlers for the "Ravi Menon" persona. Tests override per case. */
export const handlers = [
  http.get("*/api/v1/health", () =>
    HttpResponse.json({ status: "ok", db: "ok", version: "0.1.0" }),
  ),
];
