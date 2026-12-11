import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, staticSecurityHeaders } from "@/lib/security-headers";

describe("contentSecurityPolicy", () => {
  it("allows scripts only with the request nonce in production", () => {
    const csp = contentSecurityPolicy("abc123", false);
    expect(csp).toContain("script-src 'self' 'nonce-abc123' 'strict-dynamic'");
    expect(csp).not.toContain("unsafe-eval");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("upgrade-insecure-requests");
  });

  it("allows eval for dev tooling and skips the https upgrade in dev", () => {
    const csp = contentSecurityPolicy("n", true);
    expect(csp).toContain("'unsafe-eval'");
    expect(csp).not.toContain("upgrade-insecure-requests");
  });
});

describe("staticSecurityHeaders", () => {
  it("adds HSTS only when served over https", () => {
    const keys = (hsts: boolean) => staticSecurityHeaders(hsts).map((h) => h.key);
    expect(keys(true)).toContain("Strict-Transport-Security");
    expect(keys(false)).not.toContain("Strict-Transport-Security");
    expect(keys(false)).toEqual(
      expect.arrayContaining(["X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"]),
    );
  });
});
