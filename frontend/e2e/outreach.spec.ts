import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

test("preferences: turn on drafts and instant alerts; job detail: draft a cover letter and LinkedIn note, copy them", async ({
  page,
  context,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/sign-in");
  await loginAs(page, "outreach.ravi@example.com");
  await runDigestNow(page);

  const list = (await (await page.request.get("/api/v1/matches?limit=50")).json()) as {
    items: { id: string; job: { title: string; company: string } }[];
  };
  const target = list.items.find((m) => m.job.company === "Northwind Pay") ?? list.items[0];
  expect(target, "a match").toBeDefined();

  // Off by default: the panel points to preferences and offers nothing to send.
  await page.goto(`/matches/${target!.id}`);
  const panel = page.getByRole("region", { name: "Cover letter and LinkedIn note" });
  await expect(panel.getByRole("link", { name: "preferences" })).toBeVisible();
  await panel.getByRole("link", { name: "preferences" }).click();

  await page.getByRole("switch", { name: "Cover letter and LinkedIn note drafts" }).click();
  // Instant alerts (S70) are opt-in on the same screen.
  const alerts = page.getByRole("switch", { name: "Instant alerts for top matches" });
  await expect(alerts).not.toBeChecked();
  await alerts.click();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page).toHaveURL(/\/settings$/); // saving returns to Settings
  await page.goto("/settings/preferences");
  await expect(page.getByRole("switch", { name: "Instant alerts for top matches" })).toBeChecked();
  await expect(
    page.getByRole("switch", { name: "Cover letter and LinkedIn note drafts" }),
  ).toBeChecked();

  await page.goto(`/matches/${target!.id}`);
  await panel.getByRole("button", { name: "Draft cover letter and note" }).click();
  const letter = panel.getByTestId("outreach-cover-letter");
  await expect(letter).toBeVisible({ timeout: 60_000 });
  await expect(letter).toContainText(`Dear ${target!.job.company} hiring team,`);
  await expect(letter).toContainText("Ravi Menon");
  await expect(panel.getByText(/^\d+\/300 characters$/)).toBeVisible();
  await expect(
    panel.getByText(
      "Drafts only. We never send anything; copy what you like and send it yourself.",
    ),
  ).toBeVisible();
  await expect(panel.getByRole("button", { name: /send/i })).toHaveCount(0);

  await panel.getByRole("button", { name: "Copy linkedin note" }).click();
  await expect(panel.getByRole("button", { name: "Copy linkedin note" })).toHaveText("Copied");
  const note = (await panel.getByTestId("outreach-linkedin-note").textContent())!.trim();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(note);
  expect(note.length).toBeLessThanOrEqual(300);
});
