import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

test("tracker: drag to Saved, move to Applied with the menu, follow-up nudge after a week", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await loginAs(page, "tracker.ravi@example.com");
  await runDigestNow(page);

  await page.goto("/matches");
  await page.getByRole("navigation").getByRole("link", { name: "Tracker" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Tracker" })).toBeVisible();

  const recommended = page.getByRole("list", { name: "Recommended" });
  const first = recommended.getByRole("article").first();
  const title = (await first.getByRole("heading", { level: 3 }).textContent())!.trim();

  // Drag and drop.
  await first.dragTo(page.getByTestId("column-saved"));
  const saved = page.getByRole("list", { name: "Saved" });
  await expect(saved.getByRole("heading", { name: title })).toBeVisible();

  // Keyboard-operable menu.
  await saved.getByLabel(`Move ${title} to`).selectOption({ label: "Move to Applied" });
  const applied = page.getByRole("list", { name: "Applied" });
  const card = applied.getByRole("article").filter({ hasText: title });
  await expect(card).toBeVisible();
  await expect(card.getByRole("note")).toHaveCount(0); // no nudge on day one

  // A week later the tracker suggests a follow-up.
  const list = (await (await page.request.get("/api/v1/matches/tracker")).json()) as {
    columns: { id: string; items: { id: string; job: { title: string } }[] }[];
  };
  const id = list.columns
    .find((c) => c.id === "applied")!
    .items.find((i) => i.job.title === title)!.id;
  const r = await page.request.post("/api/v1/test/backdate-applied", {
    data: { match_id: id, days: 8 },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(r.status(), await r.text()).toBe(204);
  await page.reload();
  await expect(page.getByText("1 application could use a follow-up.")).toBeVisible();
  await expect(card.getByRole("note")).toContainText(/You applied to .+ 8 days ago/);
  await card.getByRole("button", { name: /^Done/ }).click();
  await expect(card.getByRole("note")).toHaveCount(0);

  // Applied jobs stay on the dashboard's Applied tab too.
  await page.goto("/matches");
  await page.getByRole("tab", { name: "Applied" }).click();
  await expect(page.getByRole("heading", { level: 2, name: title })).toBeVisible();
});
