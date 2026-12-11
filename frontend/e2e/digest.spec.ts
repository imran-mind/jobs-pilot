import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";
import { deleteMessagesTo, extractLinks, waitForMessage } from "./helpers/mailpit";

// Seeded per project (see app/cli/seed/extra.py): a digest runs once per user per day.
const DIGEST_USERS: Record<string, string> = {
  chromium: "digest.ravi@example.com",
  mobile: "digest.mobile.ravi@example.com",
};

test("run-now sends the digest; Good fit from the email is recorded", async ({
  page,
}, testInfo) => {
  const DIGEST_USER = DIGEST_USERS[testInfo.project.name];
  expect(DIGEST_USER, `no seeded digest user for ${testInfo.project.name}`).toBeDefined();
  await deleteMessagesTo(DIGEST_USER);
  await page.goto("/sign-in");
  await loginAs(page, DIGEST_USER);
  const origin = new URL(page.url()).origin;
  await runDigestNow(page);

  const email = await waitForMessage(DIGEST_USER, (m) => /worth your time/.test(m.Subject));
  expect(email.Subject).toMatch(/^\d+ jobs? worth your time · /);
  expect(email.Text).toContain("cleared your 60% bar");
  expect(email.Text).toContain("Tailored resume: ");

  const links = extractLinks(email.HTML);
  const goodFit = links.find((l) => l.includes("/api/v1/feedback/email?token="));
  const matchLink = links.find((l) => /\/matches\/[0-9a-f]{24}$/.test(l));
  expect(goodFit).toBeDefined();
  expect(matchLink).toBeDefined();

  // The first feedback link in a job block is "Good fit".
  await page.goto(goodFit!);
  await expect(page).toHaveURL(/\/feedback\/thanks\?kind=good_fit/);
  await expect(page.getByRole("heading", { name: "Thanks, noted as a good fit" })).toBeVisible();

  const matchId = matchLink!.split("/").pop();
  const detail = await page.request.get(`/api/v1/matches/${matchId}`);
  expect(((await detail.json()) as { feedback: string[] }).feedback).toContain("good_fit");

  // A second run on the same day sends nothing more.
  const again = await page.request.post("/api/v1/agent/run-now", { headers: { Origin: origin } });
  const second = ((await again.json()) as { run_id: string }).run_id;
  await expect
    .poll(
      async () =>
        (
          (await (await page.request.get(`/api/v1/agent-runs/${second}`)).json()) as {
            output_ref: { status?: string };
          }
        ).output_ref.status,
      { timeout: 30_000 },
    )
    .toBe("already_done");

  // Digest history shows the email that was just sent, with its jobs.
  await page.goto("/digests");
  const row = page.getByRole("list", { name: "Digests" }).getByRole("link").first();
  await expect(row).toContainText(/Sent · \d+ jobs?/);
  await row.click();
  await expect(page).toHaveURL(/\/digests\/[0-9a-f]{24}$/);
  await expect(
    page.getByRole("list", { name: "Matches" }).getByRole("article").first(),
  ).toBeVisible();
});
