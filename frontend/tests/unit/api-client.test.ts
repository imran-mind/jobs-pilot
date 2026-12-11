import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import {
  ApiError,
  makeApiClient,
  setUnauthorizedHandler,
  toApiError,
  unwrap,
} from "@/lib/api/client";

import { server } from "../mocks/server";

describe("toApiError", () => {
  it("maps the error envelope to a typed ApiError", () => {
    const err = toApiError(400, {
      error: { code: "otp_invalid", message: "Wrong code", details: { attempts_left: 2 } },
    });
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(400);
    expect(err.code).toBe("otp_invalid");
    expect(err.details).toEqual({ attempts_left: 2 });
  });

  it("falls back for unknown bodies", () => {
    expect(toApiError(502, "Bad gateway").code).toBe("http_error");
  });
});

describe("api client", () => {
  it("returns data on success", async () => {
    const api = makeApiClient("http://localhost");
    const data = await unwrap(api.GET("/api/v1/health"));
    expect(data.status).toBe("ok");
  });

  it("throws ApiError and calls the unauthorized handler on 401", async () => {
    server.use(
      http.get("*/api/v1/health", () =>
        HttpResponse.json(
          { error: { code: "unauthorized", message: "Sign in required" } },
          { status: 401 },
        ),
      ),
    );
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    const api = makeApiClient("http://localhost");
    await expect(unwrap(api.GET("/api/v1/health"))).rejects.toMatchObject({
      status: 401,
      code: "unauthorized",
    });
    expect(handler).toHaveBeenCalledOnce();
  });
});
