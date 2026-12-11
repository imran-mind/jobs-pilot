import { readFile } from "node:fs/promises";

import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers/auth";

const EMAIL = "privacy.ravi@example.com";

test("settings: pause and resume, export my data, delete account signs out", async ({ page }) => {
  await page.goto("/sign-in");
  await loginAs(page, EMAIL);
  await page.goto("/settings");

  const status = page.getByRole("region", { name: "Agent status" });
  await expect(status).toContainText("Your agent is active");
  await status.getByRole("button", { name: "Pause for a week" }).click();
  await expect(status).toContainText("Your agent is paused");
  await status.getByRole("button", { name: "Resume" }).click();
  await expect(status).toContainText("Your agent is active");

  await expect(page.getByTestId("usage-line")).toHaveText(
    /^This month: (\$\d+\.\d{2}|<\$0\.01) in AI usage$/,
  );

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Export (JSON)" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^jobpilot-export-\d{4}-\d{2}-\d{2}\.json$/);
  const data = JSON.parse(await readFile((await download.path())!, "utf8")) as Record<
    string,
    unknown
  >;
  expect((data.user as { email: string }).email).toBe(EMAIL);
  for (const section of ["preferences", "profile", "matches", "feedback", "digests"]) {
    expect(data).toHaveProperty(section);
  }

  await page.getByRole("button", { name: "Delete account" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete your account?" });
  const confirm = dialog.getByRole("button", { name: "Delete everything" });
  await expect(confirm).toBeDisabled();
  await dialog.getByLabel("Type DELETE to confirm").fill("DELETE");
  await confirm.click();

  await expect(page).toHaveURL(/\/sign-in$/);
  expect((await page.request.get("/api/v1/me")).status()).toBe(401);
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/sign-in$/);
});
