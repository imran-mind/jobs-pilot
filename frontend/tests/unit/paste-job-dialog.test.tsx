import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  LINKEDIN_HINT,
  PasteJobDialog,
  isLinkedInUrl,
  validateDescription,
  validateUrl,
} from "@/components/matches/paste-job-dialog";

import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn() }) }));

const JD = "Senior Backend Engineer. ".repeat(12);

beforeEach(() => push.mockReset());

describe("validation", () => {
  it("detects LinkedIn and bad links", () => {
    expect(isLinkedInUrl("https://www.linkedin.com/jobs/view/1")).toBe(true);
    expect(isLinkedInUrl("https://lnkd.in/x")).toBe(true);
    expect(isLinkedInUrl("https://boards.greenhouse.io/a/1")).toBe(false);
    expect(validateUrl("")).toBe("Paste the job's link");
    expect(validateUrl("not a url")).toBe("That doesn't look like a link");
    expect(validateUrl("ftp://x.com/a")).toBe("Use a link that starts with https://");
    expect(validateUrl("https://www.linkedin.com/jobs/view/1")).toBe(LINKEDIN_HINT);
    expect(validateUrl("https://boards.greenhouse.io/a/1")).toBeNull();
    expect(validateDescription("short")).toMatch(/too short/);
    expect(validateDescription(JD)).toBeNull();
  });
});

describe("PasteJobDialog", () => {
  it("shows the LinkedIn hint inline and switches to the description", async () => {
    const user = userEvent.setup();
    renderWithQuery(<PasteJobDialog open onOpenChange={() => {}} />);
    await user.type(screen.getByLabelText("Job link"), "https://www.linkedin.com/jobs/view/42");
    expect(screen.getByText(/We don't open LinkedIn pages/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Paste the description" }));
    expect(screen.getByLabelText("Job description")).toBeInTheDocument();
  });

  it("validates before sending", async () => {
    let called = false;
    server.use(
      http.post("*/api/v1/jobs/submit", () => {
        called = true;
        return HttpResponse.json({});
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<PasteJobDialog open onOpenChange={() => {}} />);
    await user.click(screen.getByRole("button", { name: "Score this job" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Paste the job's link");
    expect(called).toBe(false);
  });

  it("submits the description, shows progress, then opens the match", async () => {
    let body: unknown;
    let polls = 0;
    server.use(
      http.post("*/api/v1/jobs/submit", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ run_id: "r1", job_id: "j1" }, { status: 202 });
      }),
      http.get("*/api/v1/agent-runs/r1", () => {
        polls += 1;
        return HttpResponse.json({
          id: "r1",
          graph: "score_job",
          status: polls > 1 ? "succeeded" : "running",
          step: "score",
          output_ref: polls > 1 ? { match_id: "m9", job_id: "j1" } : {},
          stats: {},
          error: null,
          needs_input: null,
        });
      }),
    );
    const onOpenChange = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<PasteJobDialog open onOpenChange={onOpenChange} />);
    await user.click(screen.getByRole("tab", { name: "Paste the job description" }));
    await user.type(screen.getByLabelText("Job description"), JD);
    await user.type(screen.getByLabelText("Company (optional)"), "Acme");
    await user.click(screen.getByRole("button", { name: "Score this job" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      /Scoring it against your profile|Adding the job/,
    );
    await waitFor(() => expect(push).toHaveBeenCalledWith("/matches/m9"), { timeout: 4000 });
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(body).toEqual({ description_text: JD.trim(), title: null, company: "Acme" });
  });

  it("asks for the description when the page can't be read", async () => {
    server.use(
      http.post("*/api/v1/jobs/submit", () =>
        HttpResponse.json(
          {
            error: {
              code: "paste_description_required",
              message: "We couldn't find the job description on that page. Paste it instead.",
            },
          },
          { status: 422 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithQuery(<PasteJobDialog open onOpenChange={() => {}} />);
    await user.type(screen.getByLabelText("Job link"), "https://jobs.example.com/1");
    await user.click(screen.getByRole("button", { name: "Score this job" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Paste it instead");
    expect(screen.getByLabelText("Job description")).toBeInTheDocument();
  });
});
