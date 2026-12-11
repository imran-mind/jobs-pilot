import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { experienceSchema } from "@/components/profile/experience-dialog";
import { ProfileReview } from "@/components/profile/profile-review";
import { skillEvidence } from "@/components/profile/skills-section";
import type { Profile } from "@/lib/api/types";

import { draftProfile, profile, run } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

function serveProfile(initial: Profile) {
  const state = { current: initial };
  server.use(http.get("*/api/v1/profile", () => HttpResponse.json(state.current)));
  return state;
}

describe("ProfileReview", () => {
  it("resolves a conflict, waits for the run, then enables Looks right", async () => {
    const state = serveProfile(draftProfile);
    let body: unknown;
    server.use(
      http.post("*/api/v1/profile/conflicts/resolve", async ({ request }) => {
        body = await request.json();
        state.current = {
          ...profile,
          experiences: [{ ...profile.experiences[0], title: "Senior Software Engineer" }],
        };
        return HttpResponse.json({ run_id: "run_1", version: null });
      }),
      http.get("*/api/v1/agent-runs/:id", () => HttpResponse.json(run("succeeded"))),
    );
    const user = userEvent.setup();
    renderWithQuery(<ProfileReview mode="onboarding" onContinue={vi.fn()} />);

    expect(await screen.findByText("1 thing to confirm")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Looks right" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Senior Software Engineer · LinkedIn" }));

    expect(body).toEqual({
      resolutions: [{ conflict_id: "c_title_exp_1", value: "Senior Software Engineer" }],
    });
    await waitFor(() => expect(screen.queryByText("1 thing to confirm")).not.toBeInTheDocument());
    expect(screen.getByRole("heading", { name: "Senior Software Engineer" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Looks right" })).toBeEnabled();
  });

  it("renders sections and evidence without onboarding actions on /profile", async () => {
    serveProfile(profile);
    renderWithQuery(<ProfileReview mode="page" />);
    expect(await screen.findByRole("heading", { name: "Your profile" })).toBeInTheDocument();
    expect(screen.getByText("Flipkart · Mar 2021 – Present")).toBeInTheDocument();
    expect(screen.getByText("From resume + LinkedIn")).toBeInTheDocument();
    expect(screen.getByText("6 yrs · last used 2026")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Looks right" })).not.toBeInTheDocument();
  });

  it("validates the edit role dialog", async () => {
    serveProfile(profile);
    const user = userEvent.setup();
    renderWithQuery(<ProfileReview mode="page" />);
    const card = await screen.findByRole("article", { name: "SDE III at Flipkart" });
    await user.click(within(card).getByRole("button", { name: "Edit" }));
    const dialog = await screen.findByRole("dialog", { name: "Edit role" });
    await user.clear(within(dialog).getByLabelText("Job title"));
    await user.click(within(dialog).getByRole("button", { name: "Save role" }));
    expect(await within(dialog).findByText("Enter a job title.")).toBeInTheDocument();
  });

  it("schema rejects an end month before the start month", () => {
    const res = experienceSchema.safeParse({
      title: "SDE",
      company: "Flipkart",
      start: "2022-05",
      end: "2021-01",
      current: false,
      location: "",
      skills: "",
      bullets: "",
    });
    expect(res.success).toBe(false);
    expect(res.error?.issues[0].message).toMatch(/after the start month/);
  });

  it("adds a skill", async () => {
    const state = serveProfile(profile);
    server.use(
      http.post("*/api/v1/profile/skills", async ({ request }) => {
        const { name } = (await request.json()) as { name: string };
        state.current = {
          ...profile,
          skills: [
            ...profile.skills,
            {
              id: "skill_go",
              name,
              canonical: "go",
              years_used: 0,
              last_used: null,
              evidence: [],
              user_added: true,
            },
          ],
        };
        return HttpResponse.json(state.current, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<ProfileReview mode="page" />);
    await user.type(await screen.findByLabelText("New skill"), "Go");
    await user.click(screen.getByRole("button", { name: "Add skill" }));
    expect(await screen.findByRole("button", { name: "Remove Go" })).toBeInTheDocument();
    expect(screen.getByText("Added by you")).toBeInTheDocument();
  });

  it("rolls back an optimistic skill removal on error", async () => {
    serveProfile(profile);
    server.use(
      http.delete("*/api/v1/profile/skills/:id", async () => {
        await new Promise((r) => setTimeout(r, 50));
        return HttpResponse.json(
          { error: { code: "internal", message: "Something broke", details: {} } },
          { status: 500 },
        );
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<ProfileReview mode="page" />);
    await user.click(await screen.findByRole("button", { name: "Remove Java" }));
    expect(screen.queryByRole("button", { name: "Remove Java" })).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Remove Java" })).toBeInTheDocument();
    expect(screen.getByText("Something broke")).toBeInTheDocument();
  });

  it("shows the empty state when there is no profile", async () => {
    server.use(
      http.get("*/api/v1/profile", () =>
        HttpResponse.json(
          { error: { code: "not_found", message: "profile not found", details: {} } },
          { status: 404 },
        ),
      ),
    );
    renderWithQuery(<ProfileReview mode="page" />);
    expect(await screen.findByText("No profile yet")).toBeInTheDocument();
  });

  it("formats skill evidence", () => {
    expect(skillEvidence({ ...profile.skills[0], years_used: 0.4, last_used: null })).toBe("1 yr");
  });
});
