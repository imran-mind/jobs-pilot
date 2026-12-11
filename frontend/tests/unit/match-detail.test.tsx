import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { MatchDetail, breakdownRows, sourceLabel } from "@/components/matches/match-detail";
import {
  FALLBACK_NOTE,
  GROUNDED_NOTE,
  TailoredResumePanel,
  panelState,
} from "@/components/matches/tailored-resume-panel";
import type { TailoredResume } from "@/lib/api/types";

import { matchDetail } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const NOW = new Date("2026-12-11T05:00:00Z");

const ready: TailoredResume = {
  status: "ready",
  run_id: "r1",
  profile_version: 1,
  content: {
    headline: "Senior Backend Engineer",
    summary: [{ text: "Builds payment systems.", source_ids: ["summary"] }],
    experiences: [
      {
        experience_id: "exp_1",
        title: "SDE III",
        company: "Flipkart",
        start: "2021-03",
        end: null,
        bullets: [{ text: "Led the payouts ledger in Java and Kafka.", source_ids: ["exp_1"] }],
      },
    ],
    skills: ["Java", "Kafka"],
    education: [],
    certifications: [],
  },
  changes: [
    { what: "Moved payouts work to the top", source: "SDE III · Flipkart", source_ids: ["exp_1"] },
  ],
  grounding: { passed: true, attempts: 1 },
  formats: ["pdf", "docx"],
  error: null,
};

function api(resume: TailoredResume | null = null) {
  const feedback: unknown[] = [];
  let posted = false;
  server.use(
    http.get("*/api/v1/matches/:id", () => HttpResponse.json(matchDetail)),
    http.get("*/api/v1/matches/:id/tailored-resume", () =>
      resume || posted
        ? HttpResponse.json(posted ? ready : resume)
        : HttpResponse.json({ error: { code: "not_found", message: "nf" } }, { status: 404 }),
    ),
    http.post("*/api/v1/matches/:id/tailored-resume", () => {
      posted = true;
      return HttpResponse.json(
        { ...ready, status: "pending", content: null, changes: [], formats: [] },
        { status: 202 },
      );
    }),
    http.post("*/api/v1/feedback", async ({ request }) => {
      const body = (await request.json()) as { match_id: string; kind: string; reason?: string };
      feedback.push(body);
      return HttpResponse.json({ id: "f1", ...body, created: true }, { status: 201 });
    }),
  );
  return feedback;
}

describe("detail helpers", () => {
  it("labels the source and the breakdown", () => {
    expect(sourceLabel("greenhouse")).toBe("via Greenhouse");
    expect(sourceLabel("user_submitted")).toBe("added by you");
    const rows = breakdownRows({
      ...matchDetail,
      filters: { location: "pass", salary: "unknown" },
      filter_notes: { salary: "Salary not listed" },
    });
    expect(rows.map((r) => r.label)).toEqual([
      "Skills",
      "Seniority",
      "Domain",
      "Location / salary",
    ]);
    expect(rows[3].value).toBe("Salary not listed");
  });

  it("maps resume states to panel states", () => {
    expect(panelState(undefined)).toBe("loading");
    expect(panelState(null)).toBe("none");
    expect(panelState({ ...ready, status: "pending" })).toBe("generating");
    expect(panelState(ready)).toBe("ready");
    expect(panelState({ ...ready, status: "fallback" })).toBe("fallback");
    expect(panelState({ ...ready, status: "failed" })).toBe("failed");
    expect(panelState(null, true)).toBe("generating");
  });
});

describe("MatchDetail", () => {
  it("shows title, source, apply link and requirement markers", async () => {
    api();
    renderWithQuery(<MatchDetail matchId="m_1" now={NOW} />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Senior Backend Engineer, Payments" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/via Greenhouse/)).toBeInTheDocument();
    const apply = screen.getByRole("link", { name: /Apply on company site/ });
    expect(apply).toHaveAttribute("target", "_blank");
    expect(apply).toHaveAttribute("rel", expect.stringContaining("noopener"));
    expect(screen.getByRole("heading", { name: "92% match, and why" })).toBeInTheDocument();
    const asks = screen.getByRole("region", { name: "What they ask for" });
    const items = within(asks).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("5+ years Java");
    expect(items[0]).toHaveTextContent("Met");
    expect(items[1]).toHaveTextContent("Missing");
  });

  it("records Not for me, then an optional reason", async () => {
    const feedback = api();
    const user = userEvent.setup();
    renderWithQuery(<MatchDetail matchId="m_1" now={NOW} />);
    await user.click(await screen.findByRole("button", { name: "Not for me" }));
    const why = await screen.findByRole("group", { name: "Why not" });
    await user.click(within(why).getByRole("button", { name: "Wrong stack" }));
    expect(await screen.findByText("Got it, thanks.")).toBeInTheDocument();
    expect(feedback).toEqual([
      { match_id: "m_1", kind: "not_for_me" },
      { match_id: "m_1", kind: "not_for_me", reason: "wrong_stack" },
    ]);
  });
});

describe("TailoredResumePanel", () => {
  it("generates, polls, then shows preview, changes and downloads", async () => {
    api(null);
    const user = userEvent.setup();
    renderWithQuery(<TailoredResumePanel matchId="m_1" />);
    await user.click(await screen.findByRole("button", { name: "Generate tailored resume" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Tailoring your resume");
    expect(
      await screen.findByRole("article", { name: "Resume preview" }, { timeout: 3000 }),
    ).toHaveTextContent("Led the payouts ledger");
    await user.click(screen.getByRole("tab", { name: "What changed · 1" }));
    expect(screen.getByText("Source: SDE III · Flipkart")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download PDF" })).toHaveAttribute(
      "href",
      "/api/v1/matches/m_1/tailored-resume/file?format=pdf",
    );
    expect(screen.getByRole("link", { name: "Download DOCX" })).toBeInTheDocument();
    expect(screen.getByText(GROUNDED_NOTE)).toBeInTheDocument();
  });

  it("explains the fallback", async () => {
    api({ ...ready, status: "fallback", changes: [] });
    renderWithQuery(<TailoredResumePanel matchId="m_1" />);
    expect(await screen.findByText(FALLBACK_NOTE)).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "What changed · 0" })).toBeInTheDocument();
  });

  it("offers a retry when tailoring failed", async () => {
    api({ ...ready, status: "failed", content: null, formats: [], error: "boom" });
    renderWithQuery(<TailoredResumePanel matchId="m_1" />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Something went wrong while tailoring");
    await waitFor(() =>
      expect(within(alert).getByRole("button", { name: "Try again" })).toBeEnabled(),
    );
  });
});
