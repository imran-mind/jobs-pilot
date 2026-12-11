import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { TrackerBoard } from "@/components/tracker/tracker-board";
import type { Tracker, TrackerCard } from "@/lib/api/types";
import { moveCard } from "@/lib/hooks/use-tracker";

import { matchCard } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const card = (id: string, title: string, extra: Partial<TrackerCard> = {}): TrackerCard => ({
  ...matchCard,
  id,
  job: { ...matchCard.job, title },
  applied_at: null,
  nudge: null,
  ...extra,
});

function board(): Tracker {
  const cols = [
    ["recommended", "Recommended", "new"],
    ["saved", "Saved", "saved"],
    ["applied", "Applied", "applied"],
    ["interviewing", "Interviewing", "interviewing"],
    ["offer", "Offer", "offer"],
    ["rejected", "Rejected", "rejected"],
  ] as const;
  return {
    nudges: 1,
    columns: cols.map(([id, label, move_to]) => ({
      id,
      label,
      move_to,
      items:
        id === "recommended"
          ? [card("m1", "Senior Backend Engineer")]
          : id === "applied"
            ? [
                card("m2", "Platform Engineer", {
                  status: "applied",
                  applied_at: "2026-12-01T05:00:00Z",
                  nudge: "You applied to Northwind Pay 8 days ago. Consider a short follow-up.",
                }),
              ]
            : [],
    })),
  };
}

describe("moveCard", () => {
  it("moves a card to the top of the target column and clears its nudge", () => {
    const next = moveCard(board(), "m2", "interviewing");
    const col = (id: string) => next.columns.find((c) => c.id === id)!.items;
    expect(col("applied")).toEqual([]);
    expect(col("interviewing").map((c) => [c.id, c.status, c.nudge])).toEqual([
      ["m2", "interviewing", null],
    ]);
    expect(next.nudges).toBe(0);
    expect(moveCard(board(), "nope", "saved")).toEqual(board());
  });
});

describe("TrackerBoard", () => {
  it("shows columns, nudges, and moves a card with the keyboard menu", async () => {
    let current = board();
    const calls: unknown[] = [];
    server.use(
      http.get("*/api/v1/matches/tracker", () => HttpResponse.json(current)),
      http.post("*/api/v1/matches/:id/status", async ({ params, request }) => {
        const body = (await request.json()) as { status: string };
        calls.push([params.id, body.status]);
        const target = current.columns.find((c) => c.move_to === body.status)!.id;
        current = moveCard(current, String(params.id), target);
        return HttpResponse.json({ ...matchCard, id: params.id, status: body.status });
      }),
      http.post("*/api/v1/matches/:id/nudge/dismiss", ({ params }) => {
        calls.push([params.id, "nudge-dismissed"]);
        current = {
          ...current,
          nudges: 0,
          columns: current.columns.map((c) => ({
            ...c,
            items: c.items.map((i) => ({ ...i, nudge: null })),
          })),
        };
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<TrackerBoard />);

    expect(await screen.findByText("1 application could use a follow-up.")).toBeInTheDocument();
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual([
      "Recommended1",
      "Saved0",
      "Applied1",
      "Interviewing0",
      "Offer0",
      "Rejected0",
    ]);

    await user.selectOptions(
      screen.getByLabelText("Move Senior Backend Engineer to"),
      "Move to Saved",
    );
    const saved = screen.getByRole("list", { name: "Saved" });
    expect(await within(saved).findByText("Senior Backend Engineer")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Done/ }));
    await waitFor(() => expect(screen.queryByRole("note")).toBeNull());
    expect(calls).toEqual([
      ["m1", "saved"],
      ["m2", "nudge-dismissed"],
    ]);
  });

  it("shows an error with retry", async () => {
    server.use(http.get("*/api/v1/matches/tracker", () => HttpResponse.json({}, { status: 500 })));
    renderWithQuery(<TrackerBoard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load your tracker");
  });
});
