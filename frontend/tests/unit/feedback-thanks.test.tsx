import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { FeedbackThanks } from "@/components/feedback/thanks";
import { toKind } from "@/components/feedback/thanks-kind";

import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

describe("FeedbackThanks", () => {
  it.each([
    ["good_fit", "Thanks, noted as a good fit"],
    ["applied", "Nice. Marked as applied"],
    ["paused", "Paused for a week"],
    ["unsubscribed", "Digests paused"],
    ["expired", "This link has expired"],
    ["invalid", "This link isn't valid"],
  ] as const)("shows the %s variant", (kind, title) => {
    renderWithQuery(<FeedbackThanks kind={kind} />);
    expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Why not" })).not.toBeInTheDocument();
  });

  it("maps unknown kinds to invalid", () => {
    expect(toKind("hack")).toBe("invalid");
    expect(toKind(undefined)).toBe("invalid");
    expect(toKind("not_for_me")).toBe("not_for_me");
  });

  it("asks why for 'Not for me' and posts the reason with the token", async () => {
    let posted: unknown = null;
    server.use(
      http.post("*/api/v1/feedback/email/reason", async ({ request }) => {
        posted = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderWithQuery(<FeedbackThanks kind="not_for_me" token="signed-token-123" />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Too junior" }));
    expect(await screen.findByText("Got it, thanks.")).toBeInTheDocument();
    expect(posted).toEqual({ token: "signed-token-123", reason: "too_junior" });
    expect(screen.queryByRole("group", { name: "Why not" })).not.toBeInTheDocument();
  });

  it("shows an error when the reason can't be saved", async () => {
    server.use(
      http.post("*/api/v1/feedback/email/reason", () =>
        HttpResponse.json({ error: { code: "link_expired", message: "x" } }, { status: 400 }),
      ),
    );
    renderWithQuery(<FeedbackThanks kind="not_for_me" token="signed-token-123" />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Salary" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save that");
  });
});
