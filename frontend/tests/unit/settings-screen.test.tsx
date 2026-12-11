import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import {
  DeleteAccountDialog,
  SettingsScreen,
  agentRows,
  statusText,
} from "@/components/settings/settings-screen";

import { activeMe, preferences, profile, resumeDoc, usage } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));

const NOW = new Date("2026-12-11T05:00:00Z");

function api(me = activeMe) {
  const calls: { path: string; body?: unknown }[] = [];
  let current = me;
  server.use(
    http.get("*/api/v1/me", () => HttpResponse.json(current)),
    http.get("*/api/v1/preferences", () => HttpResponse.json(preferences)),
    http.get("*/api/v1/documents", () => HttpResponse.json([resumeDoc])),
    http.get("*/api/v1/profile", () => HttpResponse.json(profile)),
    http.get("*/api/v1/usage", () => HttpResponse.json(usage)),
    http.post("*/api/v1/agent/pause", async ({ request }) => {
      calls.push({ path: "pause", body: await request.json() });
      current = {
        ...current,
        agent: { status: "paused", paused_until: null, next_digest_at: null },
      };
      return HttpResponse.json(current);
    }),
    http.post("*/api/v1/agent/resume", () => {
      calls.push({ path: "resume" });
      current = activeMe;
      return HttpResponse.json(current);
    }),
    http.post("*/api/v1/documents", () => {
      calls.push({ path: "upload" });
      return HttpResponse.json({ ...resumeDoc, filename: "ravi_resume_v2.pdf" }, { status: 201 });
    }),
  );
  return calls;
}

describe("helpers", () => {
  it("describes the agent status and rows", () => {
    expect(statusText(activeMe, NOW)).toEqual({
      title: "Your agent is active",
      detail: "Next digest tomorrow, 8:00 AM IST.",
    });
    expect(statusText({ ...activeMe, agent: { status: "paused" } }).detail).toBe(
      "No emails until you resume it.",
    );
    const rows = agentRows(preferences);
    expect(rows[0]).toMatchObject({ id: "match-bar", href: "/settings/preferences#bar-heading" });
  });
});

describe("SettingsScreen", () => {
  it("pauses for a week, then resumes", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderWithQuery(<SettingsScreen now={NOW} />);
    await user.click(await screen.findByRole("button", { name: "Pause for a week" }));
    expect(await screen.findByText("Your agent is paused")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByText("Your agent is active")).toBeInTheDocument();
    expect(calls.map((c) => c.path)).toEqual(["pause", "resume"]);
    expect(calls[0].body).toEqual({ days: 7 });
  });

  it("shows documents and the profile summary, and replaces the resume", async () => {
    const calls = api();
    const user = userEvent.setup();
    renderWithQuery(<SettingsScreen now={NOW} />);
    const docs = await screen.findByRole("list", { name: "Documents" });
    expect(
      await within(docs).findByText(/ravi_resume.pdf · updated Fri, 11 Dec/),
    ).toBeInTheDocument();
    expect(await within(docs).findByText(/roles, \d+ skills/)).toBeInTheDocument();
    const file = new File(["%PDF-1.4"], "ravi_resume_v2.pdf", { type: "application/pdf" });
    await user.upload(screen.getByLabelText("Choose a new Resume"), file);
    expect(await screen.findByRole("button", { name: "Rebuild my profile" })).toBeInTheDocument();
    expect(calls.some((c) => c.path === "upload")).toBe(true);
  });

  it("shows this month's AI usage with a per-graph breakdown", async () => {
    api();
    const user = userEvent.setup();
    renderWithQuery(<SettingsScreen now={NOW} />);
    expect(await screen.findByTestId("usage-line")).toHaveTextContent(
      "This month: $0.43 in AI usage",
    );
    await user.click(screen.getByRole("button", { name: "Breakdown" }));
    const pop = await screen.findByRole("dialog", { name: "AI usage this month" });
    expect(within(pop).getByText("Tailored resumes")).toBeInTheDocument();
    expect(within(pop).getByText("$0.30")).toBeInTheDocument();
    expect(within(pop).getByText("Matching")).toBeInTheDocument();
    expect(within(pop).getByText("<$0.01")).toBeInTheDocument();
  });

  it("hides the breakdown when nothing was used", async () => {
    api();
    server.use(
      http.get("*/api/v1/usage", () =>
        HttpResponse.json({ ...usage, calls: 0, cost_usd: 0, by_graph: [] }),
      ),
    );
    renderWithQuery(<SettingsScreen now={NOW} />);
    expect(await screen.findByTestId("usage-line")).toHaveTextContent(
      "This month: $0.00 in AI usage",
    );
    expect(screen.queryByRole("button", { name: "Breakdown" })).not.toBeInTheDocument();
  });

  it("rejects a wrong file type before uploading", async () => {
    const calls = api();
    const user = userEvent.setup({ applyAccept: false });
    renderWithQuery(<SettingsScreen now={NOW} />);
    const file = new File(["x"], "photo.png", { type: "image/png" });
    await user.upload(await screen.findByLabelText("Choose a new Resume"), file);
    expect(await screen.findByRole("alert")).toHaveTextContent("Upload a PDF or DOCX file.");
    expect(calls).toEqual([]);
  });
});

describe("DeleteAccountDialog", () => {
  it("only deletes after typing DELETE", async () => {
    let deleted = false;
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    server.use(
      http.delete("*/api/v1/me", () => {
        deleted = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<DeleteAccountDialog open onOpenChange={() => {}} />);
    const button = screen.getByRole("button", { name: "Delete everything" });
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText("Type DELETE to confirm"), "delete");
    expect(button).toBeDisabled();
    await user.clear(screen.getByLabelText("Type DELETE to confirm"));
    await user.type(screen.getByLabelText("Type DELETE to confirm"), "DELETE");
    await user.click(button);
    await waitFor(() => expect(deleted).toBe(true));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("/sign-in"));
    vi.unstubAllGlobals();
  });
});
