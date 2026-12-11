/** Typed API client. Every backend call goes through here (openapi-fetch + generated types). */

import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./schema";

export type ErrorEnvelope = {
  error: { code: string; message: string; details?: Record<string, unknown> };
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function isEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const err = (value as { error: unknown }).error;
  return typeof err === "object" && err !== null && "code" in err && "message" in err;
}

/** Maps any error body to an ApiError. */
export function toApiError(status: number, body: unknown): ApiError {
  if (isEnvelope(body)) {
    return new ApiError(status, body.error.code, body.error.message, body.error.details ?? {});
  }
  return new ApiError(status, "http_error", "Something went wrong. Please try again.");
}

type UnauthorizedHandler = () => void;

let onUnauthorized: UnauthorizedHandler = () => {
  if (typeof window !== "undefined" && !window.location.pathname.startsWith("/sign-in")) {
    // Outside React (no router here): a full navigation also clears client state.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign("/sign-in");
  }
};

/** Tests (and the app) can replace what happens on 401. */
export function setUnauthorizedHandler(handler: UnauthorizedHandler) {
  onUnauthorized = handler;
}

const unauthorizedMiddleware: Middleware = {
  onResponse({ response }) {
    if (response.status === 401) onUnauthorized();
    return response;
  },
};

/** Paths in schema.d.ts already include `/api/v1`, so the base is just the origin. */
export function makeApiClient(baseUrl = "") {
  const client = createClient<paths>({
    baseUrl,
    credentials: "include",
    // Resolve fetch at call time so test interceptors (MSW) and polyfills apply.
    fetch: (request: Request) => globalThis.fetch(request),
  });
  client.use(unauthorizedMiddleware);
  return client;
}

export const api = makeApiClient(
  typeof window === "undefined" ? "http://localhost" : window.location.origin,
);

/**
 * Unwraps an openapi-fetch result: returns data or throws ApiError.
 * Use inside TanStack Query hooks: `queryFn: () => unwrap(api.GET("/api/v1/me"))`.
 */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (!response.ok) throw toApiError(response.status, error);
  return data as T;
}
