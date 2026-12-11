import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { SkillGapsCard, emptyNote } from "@/components/insights/skill-gaps-card";
import type { SkillGaps } from "@/lib/api/types";

import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const base: SkillGaps = { week_start: "2026-12-07", jobs_considered: 0, min_jobs: 3, gaps: [] };
const line = "Cassandra appears in 60% of jobs you liked and isn't on your profile.";

describe("SkillGapsCard", () => {
  it("explains what it needs before there is enough feedback", async () => {
    renderWithQuery(<SkillGapsCard />);
    expect(
      await screen.findByText(
        "Like or apply to 3 jobs and we'll point out skills they keep asking for.",
      ),
    ).toBeInTheDocument();
    expect(emptyNote({ ...base, jobs_considered: 5 })).toMatch(/Nothing stands out/);
  });

  it("lists this week's gaps with the honesty note", async () => {
    server.use(
      http.get("*/api/v1/insights/skill-gaps", () =>
        HttpResponse.json({
          ...base,
          jobs_considered: 5,
          gaps: [
            { skill: "Cassandra", canonical: "cassandra", count: 3, share: 0.6, message: line },
          ],
        }),
      ),
    );
    renderWithQuery(<SkillGapsCard />);
    const list = await screen.findByRole("list", { name: "Skill gaps" });
    expect(list).toHaveTextContent(line);
    expect(
      screen.getByText("Updated weekly. Only add a skill to your profile if you really have it."),
    ).toBeInTheDocument();
  });
});
