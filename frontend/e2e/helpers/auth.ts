import { expect, type Page } from "@playwright/test";

export const RAVI = "ravi.menon@example.com";
export const ONBOARDED = "onboarded.ravi@example.com";

/** Creates a session through the test-only endpoint (mounted only when ENV=test). */
export async function loginAs(page: Page, email: string = RAVI) {
  const baseURL = testBase(page);
  const res = await page.request.post("/api/v1/test/login", {
    data: { email },
    headers: { Origin: baseURL },
  });
  expect(res.ok(), await res.text()).toBeTruthy();
  return (await res.json()) as { next: string };
}

function testBase(page: Page): string {
  const url = new URL(page.url() === "about:blank" ? "http://localhost:3000" : page.url());
  return process.env.APP_BASE_URL ?? `${url.protocol}//${url.host}`;
}
