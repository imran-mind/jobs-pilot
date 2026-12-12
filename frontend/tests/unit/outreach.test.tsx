import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import {
  FAILED_NOTE,
  NEVER_SENDS_NOTE,
  OutreachPanel,
  outreachState,
} from "@/components/matches/outreach-panel";
import type { Outreach } from "@/lib/api/types";

import { preferences } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const LETTER =
  "Dear Northwind Pay hiring team,\n\nI build payment systems.\n\nBest regards,\nRavi Menon";
const NOTE = "At Flipkart I build Kafka consumers. Happy to share more if useful.";

const ready: Outreach = {
  status: "ready",
  run_id: "r1",
  profile_version: 1,
  cover_letter: LETTER,
  linkedin_message: NOTE,
  message_chars: NOTE.length,
  sources: [],
  error: null,
};

function enabled(on = true) {
  server.use(
    http.get("*/api/v1/preferences", () =>
      HttpResponse.json({ ...preferences, outreach_drafts_enabled: on }),
    ),
  );
}

describe("outreachState", () => {
  it("maps preference, draft and request to a panel state", () => {
    expect(outreachState(undefined, undefined)).toBe("loading");
    expect(outreachState(false, undefined)).toBe("off");
    expect(outreachState(true, undefined)).toBe("loading");
    expect(outreachState(true, null)).toBe("none");
    expect(outreachState(true, null, true)).toBe("drafting");
    expect(outreachState(true, { ...ready, status: "pending" })).toBe("drafting");
    expect(outreachState(true, ready)).toBe("ready");
    expect(outreachState(true, { ...ready, status: "failed" })).toBe("failed");
  });
});

describe("OutreachPanel", () => {
  it("links to preferences when drafts are off", async () => {
    renderWithQuery(<OutreachPanel matchId="m_1" />);
    const link = await screen.findByRole("link", { name: "preferences" });
    expect(link).toHaveAttribute("href", "/settings/preferences");
    expect(screen.queryByRole("button", { name: /draft/i })).not.toBeInTheDocument();
  });

  it("drafts, then shows both texts with copy buttons and the never-sends note", async () => {
    enabled();
    let posted = 0;
    server.use(
      http.post("*/api/v1/matches/:id/outreach", () => {
        posted += 1;
        return HttpResponse.json(ready, { status: 202 });
      }),
    );
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderWithQuery(<OutreachPanel matchId="m_1" />);
    await user.click(await screen.findByRole("button", { name: "Draft cover letter and note" }));
    expect(posted).toBe(1);
    expect(await screen.findByTestId("outreach-cover-letter")).toHaveTextContent(
      "Dear Northwind Pay hiring team,",
    );
    expect(screen.getByTestId("outreach-linkedin-note")).toHaveTextContent(NOTE);
    expect(screen.getByText(`${NOTE.length}/300 characters`)).toBeInTheDocument();
    expect(screen.getByText(NEVER_SENDS_NOTE)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Copy linkedin note" }));
    expect(writeText).toHaveBeenCalledWith(NOTE);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Copy linkedin note" })).toHaveTextContent(
        "Copied",
      ),
    );
    await user.click(screen.getByRole("button", { name: "Copy cover letter" }));
    expect(writeText).toHaveBeenLastCalledWith(LETTER);
    // Nothing that sends.
    expect(screen.queryByRole("button", { name: /send/i })).not.toBeInTheDocument();
  });

  it("shows no text for a failed draft and offers a retry", async () => {
    enabled();
    server.use(
      http.get("*/api/v1/matches/:id/outreach", () =>
        HttpResponse.json({
          ...ready,
          status: "failed",
          cover_letter: null,
          linkedin_message: null,
          message_chars: null,
          error: "Could not ground",
        }),
      ),
    );
    renderWithQuery(<OutreachPanel matchId="m_1" />);
    expect(await screen.findByText(FAILED_NOTE)).toBeInTheDocument();
    expect(screen.queryByTestId("outreach-cover-letter")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
