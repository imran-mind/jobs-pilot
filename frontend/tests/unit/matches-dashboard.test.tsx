import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse, delay } from "msw";
import { describe, expect, it } from "vitest";

import { hoursSaved, nextDigestLabel } from "@/components/matches/agent-sidebar";
import { MatchCard } from "@/components/matches/match-card";
import { MatchesDashboard, headline, subline } from "@/components/matches/matches-dashboard";
import { jobMetaLine } from "@/lib/format";

import { activeMe, matchCard, matchDetail, matchStats, preferences } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const NOW = new Date("2026-12-11T05:00:00Z"); // Fri 10:30 IST

function api(opts: { items?: (typeof matchCard)[]; listStatus?: number } = {}) {
  const calls: { status: string[]; body?: unknown }[] = [];
  server.use(
    http.get("*/api/v1/me", () => HttpResponse.json(activeMe)),
    http.get("*/api/v1/preferences", () => HttpResponse.json(preferences)),
    http.get("*/api/v1/matches/stats", () => HttpResponse.json(matchStats)),
    http.get("*/api/v1/matches", ({ request }) => {
      calls.push({ status: new URL(request.url).searchParams.getAll("status") });
      if (opts.listStatus)
        return HttpResponse.json(
          { error: { code: "internal", message: "boom" } },
          { status: opts.listStatus },
        );
      return HttpResponse.json({
        items: opts.items ?? [matchCard],
        next_cursor: null,
        jobs_checked: 412,
      });
    }),
    http.get("*/api/v1/matches/:id", () => HttpResponse.json(matchDetail)),
  );
  return calls;
}

describe("copy helpers", () => {
  it("formats header, meta line, next digest and time saved", () => {
    expect(headline(1)).toBe("1 match today");
    expect(headline(6)).toBe("6 matches today");
    expect(subline(412)).toBe("Out of 412 new jobs checked overnight. Sorted by match.");
    expect(subline(null)).toBe("Sorted by match.");
    expect(jobMetaLine(matchCard.job)).toBe("Northwind Pay · Bangalore, IN · Hybrid · ₹48–62 L");
    expect(jobMetaLine({ company: "A", location: "Remote, India", work_mode: "remote" })).toBe(
      "A · Remote, India",
    );
    expect(nextDigestLabel(activeMe, NOW)).toBe("Tomorrow, 8:00 AM IST");
    expect(nextDigestLabel({ ...activeMe, agent: { status: "paused" } }, NOW)).toBe("Paused");
    expect(hoursSaved(7.9)).toBe("~8h");
    expect(hoursSaved(0.4)).toBe("~24m");
  });
});

describe("MatchCard", () => {
  it("shows why-fits and one gap, and toggles details with aria-expanded", async () => {
    api();
    const user = userEvent.setup();
    renderWithQuery(<MatchCard match={matchCard} onStatus={() => {}} now={NOW} />);
    expect(screen.getByText("92% match")).toBeInTheDocument();
    expect(screen.getByText("1 day ago")).toBeInTheDocument();
    expect(screen.getByText("No Go experience listed")).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: "Show details" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Hide details");
    const about = await screen.findByRole("region", { name: "About Northwind Pay" });
    expect(within(about).getByText(/40,000 merchants/)).toBeInTheDocument();
    expect(within(about).getByText("Fintech")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Job description" })).toHaveTextContent(
      "5+ years Java",
    );

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region", { name: "About Northwind Pay" })).not.toBeInTheDocument();
  });
});

describe("MatchesDashboard", () => {
  it("renders header, cards and the agent sidebar", async () => {
    api();
    renderWithQuery(<MatchesDashboard now={NOW} />);
    expect(await screen.findByRole("heading", { name: "1 match today" })).toBeInTheDocument();
    expect(screen.getByText(/Out of 412 new jobs/)).toBeInTheDocument();
    const sidebar = screen.getByRole("complementary", { name: "Your agent" });
    expect(await within(sidebar).findByText("Tomorrow, 8:00 AM IST")).toBeInTheDocument();
    expect(within(sidebar).getByText("31")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Paste its link" })).toBeInTheDocument();
  });

  it("marks applied optimistically and sends the status", async () => {
    api();
    let posted: unknown;
    server.use(
      http.post("*/api/v1/matches/:id/status", async ({ request }) => {
        posted = await request.json();
        await delay(200);
        return HttpResponse.json({ ...matchCard, status: "applied" });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<MatchesDashboard now={NOW} />);
    const toggle = await screen.findByRole("switch", { name: /Applied to Senior Backend/ });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    await waitFor(() => expect(posted).toEqual({ status: "applied" }));
  });

  it("rolls back the applied toggle when the request fails", async () => {
    api();
    server.use(
      http.post("*/api/v1/matches/:id/status", () =>
        HttpResponse.json({ error: { code: "internal", message: "no" } }, { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    renderWithQuery(<MatchesDashboard now={NOW} />);
    const toggle = await screen.findByRole("switch", { name: /Applied to/ });
    await user.click(toggle);
    await waitFor(() => expect(toggle).toHaveAttribute("aria-checked", "false"));
  });

  it("switches filter tabs", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderWithQuery(<MatchesDashboard now={NOW} />);
    await screen.findByRole("heading", { name: "1 match today" });
    await user.click(screen.getByRole("tab", { name: "Saved" }));
    await waitFor(() => expect(calls.some((c) => c.status.join() === "saved")).toBe(true));
  });

  it("shows when the next digest comes when there are no matches yet", async () => {
    api({ items: [] });
    renderWithQuery(<MatchesDashboard now={NOW} />);
    expect(
      await screen.findByText("No matches yet today. Your next digest is tomorrow, 8:00 AM IST."),
    ).toBeInTheDocument();
  });

  it("shows skeletons while loading", async () => {
    api();
    server.use(
      http.get("*/api/v1/matches", async () => {
        await delay("infinite");
        return HttpResponse.json({});
      }),
    );
    renderWithQuery(<MatchesDashboard now={NOW} />);
    expect(await screen.findByLabelText("Loading matches")).toBeInTheDocument();
  });

  it("shows a retry on error", async () => {
    api({ listStatus: 500 });
    const user = userEvent.setup();
    renderWithQuery(<MatchesDashboard now={NOW} />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("We couldn't load your matches.");
    api();
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("article")).toBeInTheDocument();
  });
});
