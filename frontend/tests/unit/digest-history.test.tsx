import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  DigestDetailView,
  DigestHistory,
  checkedLine,
  statusLabel,
} from "@/components/digests/digest-history";
import type { Digest } from "@/lib/api/types";

import { matchCard } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const sent: Digest = {
  id: "d2",
  digest_date: "2026-12-11",
  status: "sent",
  sent_at: "2026-12-11T02:30:00Z",
  match_count: 3,
  jobs_checked: 412,
  threshold: 75,
};
const empty: Digest = {
  ...sent,
  id: "d1",
  digest_date: "2026-12-10",
  status: "skipped_empty",
  match_count: 0,
};

describe("labels", () => {
  it("names each status", () => {
    expect(statusLabel(sent)).toBe("Sent · 3 jobs");
    expect(statusLabel({ status: "sent", match_count: 1 })).toBe("Sent · 1 job");
    expect(statusLabel(empty)).toBe("Nothing cleared your bar");
    expect(statusLabel({ status: "failed", match_count: 0 })).toBe("Failed to send");
    expect(statusLabel({ status: "pending", match_count: 0 })).toBe("Sending…");
    expect(checkedLine(sent)).toBe("412 jobs checked · 75% bar");
  });
});

describe("DigestHistory", () => {
  it("lists digests; only sent ones open", async () => {
    server.use(
      http.get("*/api/v1/digests", () =>
        HttpResponse.json({ items: [sent, empty], next_cursor: null }),
      ),
    );
    renderWithQuery(<DigestHistory />);
    const list = await screen.findByRole("list", { name: "Digests" });
    const rows = within(list).getAllByRole("listitem");
    expect(within(rows[0]).getByRole("link")).toHaveAttribute("href", "/digests/d2");
    expect(rows[0]).toHaveTextContent("Fri, 11 Dec");
    expect(rows[1]).toHaveTextContent("Nothing cleared your bar");
    expect(within(rows[1]).queryByRole("link")).toBeNull();
  });

  it("has an empty state", async () => {
    server.use(
      http.get("*/api/v1/digests", () => HttpResponse.json({ items: [], next_cursor: null })),
    );
    renderWithQuery(<DigestHistory />);
    expect(await screen.findByText(/No digests yet/)).toBeInTheDocument();
  });

  it("shows the match cards of one digest", async () => {
    server.use(
      http.get("*/api/v1/digests/d2", () => HttpResponse.json({ ...sent, matches: [matchCard] })),
    );
    renderWithQuery(<DigestDetailView digestId="d2" />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Fri, 11 Dec" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("article")).toHaveTextContent("Senior Backend Engineer, Payments");
  });
});
