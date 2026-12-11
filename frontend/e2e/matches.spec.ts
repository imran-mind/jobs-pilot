import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

// Seeded per project (see app/cli/seed/extra.py): matching runs once per user per day.
const USERS: Record<string, string> = {
  chromium: "matches.ravi@example.com",
  mobile: "matches.mobile.ravi@example.com",
};

test("dashboard: matches render, details toggle, mark applied, open detail", async ({
  page,
}, testInfo) => {
  const email = USERS[testInfo.project.name];
  expect(email, `no seeded matches user for ${testInfo.project.name}`).toBeDefined();
  await page.goto("/sign-in");
  await loginAs(page, email);
  await runDigestNow(page);

  await page.goto("/matches");
  await expect(
    page.getByRole("heading", { level: 1, name: /^\d+ match(es)? today$/ }),
  ).toBeVisible();
  await expect(page.getByText(/new jobs checked overnight/)).toBeVisible();
  const sidebar = page.getByRole("complementary", { name: "Your agent" });
  await expect(sidebar.getByText("60%")).toBeVisible();

  const cards = page.getByRole("list", { name: "Matches" }).getByRole("article");
  await expect(cards.first()).toBeVisible();
  const card = cards.first();
  const title = (await card.getByRole("heading", { level: 2 }).textContent())!.trim();
  await expect(card.getByText(/^\d+% match$/)).toBeVisible();

  const toggle = card.getByRole("button", { name: "Show details" });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(card.getByRole("button", { name: "Hide details" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  await expect(card.getByRole("region", { name: "Job description" })).toBeVisible();
  await expect(card.getByRole("region", { name: /^About / })).toBeVisible();

  const applied = card.getByRole("switch", { name: `Applied to ${title}` });
  await applied.click();
  await expect(applied).toHaveAttribute("aria-checked", "true");
  await page.getByRole("tab", { name: "Applied" }).click();
  await expect(
    page.getByRole("list", { name: "Matches" }).getByRole("heading", { name: title }),
  ).toBeVisible();

  await page.getByRole("tab", { name: "All" }).click();
  await page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: title }) })
    .getByRole("link", { name: "View & tailored resume" })
    .click();
  await expect(page).toHaveURL(/\/matches\/[0-9a-f]{24}$/);
});
