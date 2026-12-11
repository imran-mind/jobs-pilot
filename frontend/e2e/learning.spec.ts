import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

test("feedback: passing on a company suggests excluding it; yes adds a hard filter", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await loginAs(page, "learn.ravi@example.com");
  await runDigestNow(page);

  const list = (await (await page.request.get("/api/v1/matches?limit=50")).json()) as {
    items: { id: string; job: { title: string; company: string } }[];
  };
  const target = list.items[0];
  expect(target, "a match to give feedback on").toBeDefined();

  await page.goto(`/matches/${target.id}`);
  await page.getByRole("button", { name: "Not for me" }).click();
  await page
    .getByRole("group", { name: "Why not" })
    .getByRole("button", { name: "Company" })
    .click();
  await expect(page.getByText("Got it, thanks.")).toBeVisible();

  await page.goto("/matches");
  const banner = page.getByRole("region", { name: "Suggestions from your feedback" });
  await expect(banner).toContainText(`Stop showing jobs at ${target.job.company}?`);
  await banner.getByRole("button", { name: `Yes, stop showing ${target.job.company}` }).click();
  await expect(banner).toBeHidden();

  const prefs = (await (await page.request.get("/api/v1/preferences")).json()) as {
    excluded_companies: string[];
  };
  expect(prefs.excluded_companies).toContain(target.job.company);

  // Settings explains learning; one rating is not enough to change scoring yet.
  await page.goto("/settings");
  await expect(page.getByTestId("learned-block")).toContainText(
    "Rate 6 more jobs and your agent starts learning what you like.",
  );
});
