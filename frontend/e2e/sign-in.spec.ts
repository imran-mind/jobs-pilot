import { expect, test } from "@playwright/test";

import { deleteMessagesTo, extractCode, waitForMessage } from "./helpers/mailpit";

const EMAIL = "e2e.signin@example.com";

test.beforeEach(async () => {
  await deleteMessagesTo(EMAIL);
});

test("sign in with an emailed one-time code lands on upload", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(
    page.getByRole("heading", { name: "The few jobs worth your time, every morning." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /google/i })).toHaveCount(0);

  await page.getByLabel("Email").fill(EMAIL);
  await page.getByRole("button", { name: "Continue with email" }).click();
  await expect(page.getByText(`We sent a 6-digit code to ${EMAIL}`)).toBeVisible();

  const mail = await waitForMessage(EMAIL, (m) => m.Subject.startsWith("Your JobPilot code"));
  const code = extractCode(mail.Text);

  // A wrong code first shows a helpful error.
  const wrong = code === "000000" ? "111111" : "000000";
  await page.getByLabel("6-digit code").fill(wrong);
  await expect(page.getByText("That code isn't right. 4 tries left.")).toBeVisible();

  await page.getByLabel("6-digit code").fill(code);
  await expect(page).toHaveURL(/\/onboarding\/upload$/);
});

test("unauthenticated visitors are sent to sign-in", async ({ page }) => {
  await page.goto("/matches");
  await expect(page).toHaveURL(/\/sign-in$/);
});
