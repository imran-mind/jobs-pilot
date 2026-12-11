import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers/auth";

const JD = `Senior Backend Engineer, Payments Platform
Acme Fintech is hiring in Bangalore (hybrid).
• 6+ years building backend services in Java
• Kafka and event-driven systems at scale
• Experience with payments, ledgers or reconciliation
• Mentor engineers and own services end to end`;

test("paste a job description: lands on the job detail with a score", async ({ page }) => {
  await page.goto("/sign-in");
  await loginAs(page, "paste.ravi@example.com");
  await page.goto("/matches");

  await page.getByRole("button", { name: "Paste its link" }).click();
  const dialog = page.getByRole("dialog", { name: "Score a job you found" });
  await dialog.getByLabel("Job link").fill("https://www.linkedin.com/jobs/view/4012345");
  await expect(dialog.getByText(/We don't open LinkedIn pages/)).toBeVisible();
  await dialog.getByRole("button", { name: "Paste the description" }).click();
  await dialog.getByLabel("Job description", { exact: true }).fill(JD);
  await dialog.getByLabel("Company (optional)").fill("Acme Fintech");
  await dialog.getByRole("button", { name: "Score this job" }).click();

  await expect(page).toHaveURL(/\/matches\/[0-9a-f]{24}$/, { timeout: 60_000 });
  await expect(
    page.getByRole("heading", { level: 1, name: "Senior Backend Engineer, Payments Platform" }),
  ).toBeVisible();
  await expect(page.getByText(/Acme Fintech/).first()).toBeVisible();
  await expect(page.getByText(/added by you/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /^\d+% match, and why$/ })).toBeVisible();
});
