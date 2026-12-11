import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { PreferencesForm } from "@/components/preferences/preferences-form";
import { PreferencesScreen } from "@/components/preferences/preferences-screen";
import type { PreferencesIn } from "@/lib/api/types";

import { me, preferences } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

function renderForm(onSubmit = vi.fn()) {
  renderWithQuery(
    <PreferencesForm
      initial={preferences}
      timezone="Asia/Kolkata"
      submitLabel="Start my agent"
      submitting={false}
      onSubmit={onSubmit}
    />,
  );
  return onSubmit;
}

describe("PreferencesForm", () => {
  it("needs at least one work mode", async () => {
    const onSubmit = renderForm();
    const user = userEvent.setup();
    for (const name of ["Remote", "Hybrid", "On-site"]) {
      await user.click(screen.getByRole("button", { name }));
    }
    await user.click(screen.getByRole("button", { name: "Start my agent" }));
    expect(await screen.findByText("Pick at least one work mode.")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("keeps presets and slider in sync", async () => {
    renderForm();
    const user = userEvent.setup();
    const slider = screen.getByRole("slider", { name: "Match bar" });
    expect(screen.getByTestId("threshold-value")).toHaveTextContent("75%");
    expect(screen.getByRole("button", { name: "75%" })).toHaveAttribute("aria-pressed", "true");

    await user.click(screen.getByRole("button", { name: "90%" }));
    expect(screen.getByTestId("threshold-value")).toHaveTextContent("90%");
    expect(slider).toHaveAttribute("aria-valuenow", "90");

    slider.focus();
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    expect(screen.getByTestId("threshold-value")).toHaveTextContent("89%");
    expect(screen.getByRole("button", { name: "90%" })).toHaveAttribute("aria-pressed", "false");
  });

  it("collapses and expands More filters", async () => {
    renderForm();
    const user = userEvent.setup();
    const toggle = screen.getByRole("button", { name: /More filters/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Notice period (days)")).not.toBeInTheDocument();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Notice period (days)")).toBeInTheDocument();
    await user.click(toggle);
    expect(screen.queryByLabelText("Notice period (days)")).not.toBeInTheDocument();
  });

  it("submits the API payload shape", async () => {
    const onSubmit = renderForm();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Add target titles"), "Staff Engineer{Enter}");
    await user.type(screen.getByLabelText("Add locations"), "Remote · global{Enter}");
    await user.click(screen.getByRole("button", { name: "On-site" }));
    await user.type(screen.getByLabelText("Minimum salary (per year)"), "4000000");
    await user.click(screen.getByRole("button", { name: /More filters/ }));
    await user.type(screen.getByLabelText("Notice period (days)"), "30");
    await user.click(screen.getByRole("button", { name: "80%" }));
    await user.click(screen.getByRole("button", { name: "Up to 5" }));
    await user.selectOptions(screen.getByLabelText("How often"), "weekdays");
    await user.click(screen.getByRole("switch", { name: "Tailored resume for each job" }));
    await user.click(screen.getByRole("switch", { name: "Cover letter and LinkedIn note drafts" }));
    expect(screen.getByText(/when it scores 90% or more/)).toBeInTheDocument();
    await user.click(screen.getByRole("switch", { name: "Instant alerts for top matches" }));
    await user.click(screen.getByRole("button", { name: "Start my agent" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    const [body, tz] = onSubmit.mock.calls[0] as [PreferencesIn, string];
    expect(tz).toBe("Asia/Kolkata");
    expect(body).toEqual({
      target_titles: ["Senior Software Engineer", "Staff Engineer"],
      locations: [preferences.locations![0], { label: "Remote · global", kind: "city" }],
      work_modes: ["hybrid", "remote"],
      salary_floor: { amount: 4000000, currency: "INR", period: "year" },
      company_sizes: [],
      excluded_industries: [],
      excluded_companies: [],
      work_authorization: [],
      notice_period_days: 30,
      match_threshold: 80,
      max_jobs_per_digest: 5,
      delivery_time: "08:00",
      frequency: "weekdays",
      tailored_resumes_enabled: false,
      outreach_drafts_enabled: true,
      instant_alerts_enabled: true,
      alert_threshold: 90,
      tailor_top_k: 3,
    });
  });
});

describe("PreferencesScreen", () => {
  it("saves then activates the agent in onboarding", async () => {
    const calls: string[] = [];
    server.use(
      http.get("*/api/v1/me", () => HttpResponse.json(me)),
      http.get("*/api/v1/preferences", () => HttpResponse.json(preferences)),
      http.put("*/api/v1/preferences", async ({ request }) => {
        calls.push("save");
        return HttpResponse.json({ ...((await request.json()) as object), saved: true });
      }),
      http.post("*/api/v1/agent/activate", () => {
        calls.push("activate");
        return HttpResponse.json({ ...me, onboarding_step: "done", agent: { status: "active" } });
      }),
    );
    const onDone = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<PreferencesScreen mode="onboarding" onDone={onDone} />);
    await user.click(await screen.findByRole("button", { name: "Start my agent" }));
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(calls).toEqual(["save", "activate"]);
  });

  it("shows the activation error and stays", async () => {
    server.use(
      http.get("*/api/v1/me", () => HttpResponse.json(me)),
      http.get("*/api/v1/preferences", () => HttpResponse.json(preferences)),
      http.put("*/api/v1/preferences", () => HttpResponse.json({ ...preferences, saved: true })),
      http.post("*/api/v1/agent/activate", () =>
        HttpResponse.json(
          {
            error: {
              code: "conflicts_open",
              message: "Confirm the differences in your profile first",
              details: {},
            },
          },
          { status: 409 },
        ),
      ),
    );
    const onDone = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<PreferencesScreen mode="onboarding" onDone={onDone} />);
    await user.click(await screen.findByRole("button", { name: "Start my agent" }));
    expect(await screen.findByText(/Confirm the differences/)).toBeInTheDocument();
    expect(onDone).not.toHaveBeenCalled();
  });
});
