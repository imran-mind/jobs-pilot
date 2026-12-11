import { expect, type Page } from "@playwright/test";

/** Runs the user's digest now (matching → tailoring → email) and waits for it to finish. */
export async function runDigestNow(page: Page): Promise<string> {
  const origin = new URL(page.url()).origin;
  const started = await page.request.post("/api/v1/agent/run-now", { headers: { Origin: origin } });
  expect(started.status(), await started.text()).toBe(202);
  const { run_id } = (await started.json()) as { run_id: string };
  await expect
    .poll(
      async () => {
        const run = await page.request.get(`/api/v1/agent-runs/${run_id}`);
        return ((await run.json()) as { status: string }).status;
      },
      { timeout: 60_000 },
    )
    .toBe("succeeded");
  return run_id;
}
