import { expect, test } from "@playwright/test";

import { runDigestNow } from "./helpers/agent";
import { loginAs } from "./helpers/auth";

test("dashboard: skills the liked jobs keep asking for, missing from the profile", async ({
  page,
}) => {
  await page.goto("/sign-in");
  await loginAs(page, "insights.ravi@example.com");
  await runDigestNow(page);

  const origin = new URL(page.url()).origin;
  // Two jobs Ravi found himself, both asking for distributed systems (not on his profile).
  for (const [title, text] of [
    ["Senior Backend Engineer, Routing", "Orbit Logistics routes 2M parcels a day."],
    ["Staff Engineer, Storage", "Kestrel Cloud storage team."],
  ]) {
    const r = await page.request.post("/api/v1/jobs/submit", {
      data: { title, description_text: `${text} Java, Kafka, distributed systems.` },
      headers: { Origin: origin },
    });
    expect(r.status(), await r.text()).toBe(202);
    const { run_id } = (await r.json()) as { run_id: string };
    await expect
      .poll(
        async () =>
          (
            (await (await page.request.get(`/api/v1/agent-runs/${run_id}`)).json()) as {
              status: string;
            }
          ).status,
        { timeout: 60_000 },
      )
      .toBe("succeeded");
  }

  // Like every match before the week's insight is first computed.
  const list = (await (await page.request.get("/api/v1/matches?limit=50")).json()) as {
    items: { id: string }[];
  };
  expect(list.items.length).toBeGreaterThanOrEqual(3);
  for (const m of list.items) {
    const r = await page.request.post("/api/v1/feedback", {
      data: { match_id: m.id, kind: "good_fit" },
      headers: { Origin: origin },
    });
    expect(r.status()).toBeLessThan(300);
  }

  await page.goto("/matches");
  const card = page.getByRole("region", { name: "Skills worth a look" });
  const gaps = card.getByRole("list", { name: "Skill gaps" });
  await expect(gaps).toBeVisible();
  await expect(gaps.getByRole("listitem").first()).toHaveText(
    /^Distributed Systems appears in \d+% of jobs you liked and isn't on your profile\.$/,
  );
  await expect(
    card.getByText("Updated weekly. Only add a skill to your profile if you really have it."),
  ).toBeVisible();
});
