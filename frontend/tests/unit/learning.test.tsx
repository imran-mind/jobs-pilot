import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { LearnedBlock, learningStatus } from "@/components/learning/learned-block";
import { SuggestionsBanner } from "@/components/learning/suggestions-banner";
import type { Learning, Suggestion } from "@/lib/api/types";

import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const inactive: Learning = {
  active: false,
  feedback_used: 2,
  min_feedback: 6,
  weights: { skills: 0.45, seniority: 0.2, domain: 0.15, semantic: 0.2 },
  defaults: { skills: 0.45, seniority: 0.2, domain: 0.15, semantic: 0.2 },
  deltas: { skills: 0, seniority: 0, domain: 0, semantic: 0 },
  explanations: [],
};
const active: Learning = {
  ...inactive,
  active: true,
  feedback_used: 12,
  weights: { skills: 0.4, seniority: 0.28, domain: 0.14, semantic: 0.18 },
  deltas: { skills: -0.05, seniority: 0.08, domain: -0.01, semantic: -0.02 },
  explanations: [
    "Seniority fit counts more (+8 pts of the match %): you passed on 4 jobs at the wrong level",
    "Skills fit counts less (−5 pts): it mattered less in the jobs you picked",
  ],
};
const crypto: Suggestion = {
  id: "s1",
  kind: "exclude_industry",
  value: "Crypto",
  evidence: 2,
  message: "Stop showing Crypto companies? You passed on 2 of them because of the company.",
  status: "pending",
  created_at: "2026-12-11T05:00:00Z",
};

describe("learningStatus", () => {
  it("counts down to learning, then explains", () => {
    expect(learningStatus(inactive)).toBe(
      "Rate 4 more jobs and your agent starts learning what you like.",
    );
    expect(learningStatus({ ...inactive, feedback_used: 5 })).toMatch(/^Rate 1 more job and/);
    expect(learningStatus({ ...inactive, feedback_used: 9 })).toMatch(/^Nothing to adjust yet/);
    expect(learningStatus(active)).toMatch(/adjusted how it scores jobs/);
  });
});

describe("LearnedBlock", () => {
  it("lists what changed and resets to defaults", async () => {
    let current = active;
    let resets = 0;
    server.use(
      http.get("*/api/v1/learning", () => HttpResponse.json(current)),
      http.delete("*/api/v1/learning", () => {
        resets += 1;
        current = inactive;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<LearnedBlock />);
    expect(await screen.findByText(/Seniority fit counts more/)).toBeInTheDocument();
    expect(screen.getByText(/Skills fit counts less/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reset to default scoring" }));
    expect(await screen.findByText(/Rate 4 more jobs/)).toBeInTheDocument();
    expect(resets).toBe(1);
    expect(screen.queryByRole("button", { name: "Reset to default scoring" })).toBeNull();
  });
});

describe("SuggestionsBanner", () => {
  it("renders nothing without suggestions", async () => {
    const { container } = renderWithQuery(<SuggestionsBanner />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it("accepts or dismisses a suggestion", async () => {
    const calls: string[] = [];
    const company: Suggestion = {
      ...crypto,
      id: "s2",
      kind: "exclude_company",
      value: "CoinVault",
      message: "Stop showing jobs at CoinVault? You passed on a job there because of the company.",
    };
    server.use(
      http.get("*/api/v1/suggestions", () => HttpResponse.json([crypto, company])),
      http.post("*/api/v1/suggestions/:id/:action", ({ params }) => {
        calls.push(`${params.id}:${params.action}`);
        const s = params.id === "s1" ? crypto : company;
        return HttpResponse.json({
          ...s,
          status: params.action === "accept" ? "accepted" : "dismissed",
        });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<SuggestionsBanner />);
    expect(await screen.findByText(/Stop showing Crypto companies\?/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, stop showing Crypto" }));
    await waitFor(() => expect(screen.queryByText(/Stop showing Crypto/)).toBeNull());
    await user.click(screen.getByRole("button", { name: "No, keep showing CoinVault" }));
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Suggestions from your feedback" })).toBeNull(),
    );
    expect(calls).toEqual(["s1:accept", "s2:dismiss"]);
  });
});
