import { expect, test } from "@playwright/test";

import { ONBOARDED, loginAs } from "./helpers/auth";

test("signed-in user sees the app shell", async ({ page }) => {
  await page.goto("/sign-in");
  await loginAs(page, ONBOARDED);
  await page.goto("/matches");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "JobPilot" })).toBeVisible();
  for (const name of ["Matches", "Profile", "Digest", "Settings"]) {
    await expect(nav.getByRole("link", { name, exact: true })).toBeVisible();
  }
  await expect(nav.getByRole("link", { name: "Matches", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
});
