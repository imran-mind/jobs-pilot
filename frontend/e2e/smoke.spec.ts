import { expect, test } from "@playwright/test";

import { ONBOARDED, RAVI, loginAs } from "./helpers/auth";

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

test("app pages send users who haven't finished onboarding to their step", async ({ page }) => {
  await page.goto("/sign-in");
  await loginAs(page, RAVI);
  await page.goto("/matches");
  await expect(page).toHaveURL(/\/onboarding\/upload$/);
});

test("account menu signs out", async ({ page }) => {
  await page.goto("/sign-in");
  await loginAs(page, ONBOARDED);
  await page.goto("/matches");
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/sign-in$/);
});
