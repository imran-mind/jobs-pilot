import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

test("job detail: generate a tailored resume, see what changed, download PDF and DOCX", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await loginAs(page, "tailor.ravi@example.com");
  await runDigestNow(page); // tailors only the top match (tailor_top_k = 1)

  const list = (await (await page.request.get("/api/v1/matches?limit=50")).json()) as {
    items: { id: string; has_tailored_resume: boolean; job: { title: string } }[];
  };
  const target = list.items.find((m) => !m.has_tailored_resume);
  expect(target, "a match without a tailored resume").toBeDefined();

  await page.goto(`/matches/${target!.id}`);
  await expect(page.getByRole("heading", { level: 1, name: target!.job.title })).toBeVisible();
  await expect(page.getByRole("link", { name: /Apply on company site/ })).toHaveAttribute(
    "target",
    "_blank",
  );
  await expect(page.getByRole("heading", { name: /^\d+% match, and why$/ })).toBeVisible();

  await page.getByRole("button", { name: "Generate tailored resume" }).click();
  const preview = page.getByRole("article", { name: "Resume preview" });
  await expect(preview).toBeVisible({ timeout: 60_000 });
  await page.getByRole("tab", { name: /^What changed · \d+$/ }).click();
  await expect(page.getByText(/^Source: /).first()).toBeVisible();
  await expect(
    page.getByText("Every line traces back to your profile. Nothing invented."),
  ).toBeVisible();

  for (const format of ["PDF", "DOCX"]) {
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("link", { name: `Download ${format}` }).click(),
    ]);
    expect(download.suggestedFilename()).toMatch(new RegExp(`\\.${format.toLowerCase()}$`));
    expect(await download.failure()).toBeNull();
  }
});
