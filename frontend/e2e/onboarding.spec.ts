import path from "node:path";

import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers/auth";

const ONBOARDING = "onboarding.ravi@example.com";
const DOCS = path.resolve(__dirname, "../../backend/tests/fixtures/documents");

test("onboarding: upload, resolve the Flipkart title, set preferences, start the agent", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await loginAs(page, ONBOARDING);
  await page.goto("/onboarding/upload");

  // Step 1: upload fixtures → reaches the review screen.
  await expect(page.getByRole("heading", { name: "Who are you?" })).toBeVisible();
  const build = page.getByRole("button", { name: "Build my profile" });
  await expect(build).toBeDisabled();
  await page.getByLabel("Resume file").setInputFiles(path.join(DOCS, "ravi_resume.pdf"));
  await expect(page.getByText("ravi_resume.pdf")).toBeVisible();
  await page.getByLabel("LinkedIn file").setInputFiles(path.join(DOCS, "ravi_linkedin.pdf"));
  await expect(page.getByText("ravi_linkedin.pdf")).toBeVisible();
  await build.click();

  await expect(page).toHaveURL(/\/onboarding\/profile$/, { timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Here's what we understood" })).toBeVisible();

  // Step 2: resolve the Flipkart title conflict.
  await expect(page.getByText(/thing(s)? to confirm/)).toBeVisible();
  const looksRight = page.getByRole("button", { name: "Looks right" });
  await expect(looksRight).toBeDisabled();
  await page.getByRole("button", { name: "Senior Software Engineer · LinkedIn" }).click();
  await expect(page.getByText(/thing(s)? to confirm/)).toBeHidden({ timeout: 30_000 });
  await expect(
    page.getByRole("article", { name: "Senior Software Engineer at Flipkart" }),
  ).toBeVisible();
  await expect(page.getByRole("heading", { name: "Skills, with evidence" })).toBeVisible();
  await expect(looksRight).toBeEnabled();
  await looksRight.click();

  // Step 3: preferences → Start my agent → /matches.
  await expect(page).toHaveURL(/\/onboarding\/preferences$/);
  await expect(page.getByText(/Filters are strict/)).toBeVisible();
  await page.getByLabel("Add locations").fill("Remote · global");
  await page.getByLabel("Add locations").press("Enter");
  await page.getByRole("button", { name: "80%" }).click();
  await expect(page.getByTestId("threshold-value")).toHaveText("80%");
  // The preview is a deterministic estimate over last week's ingested jobs.
  await expect(page.getByTestId("threshold-preview")).toContainText(/Last week you'd have got/);
  await page.getByRole("button", { name: "Up to 5" }).click();
  await page.getByRole("button", { name: "Start my agent" }).click();

  await expect(page).toHaveURL(/\/matches$/, { timeout: 15_000 });

  // Settings shows the saved preferences without the onboarding chrome.
  await page.goto("/settings");
  await expect(page.locator("#match-bar")).toContainText("80%");
  await page.getByRole("link", { name: "Change match bar" }).click();
  await expect(page).toHaveURL(/\/settings\/preferences#bar-heading$/);
  await expect(page.getByTestId("threshold-value")).toHaveText("80%");
  await expect(page.getByRole("list", { name: "Locations" })).toContainText("Remote · global");
  await expect(page.getByRole("list", { name: "Onboarding progress" })).toHaveCount(0);

  // The profile is reachable at /profile after onboarding.
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
});
