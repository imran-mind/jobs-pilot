"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { AgentRun } from "@/lib/api/types";
import { RUN_POLL_MS } from "@/lib/constants";

export const TERMINAL_STATUSES = ["succeeded", "failed", "needs_input"] as const;

export function isSettled(run: AgentRun | undefined): boolean {
  return !!run && (TERMINAL_STATUSES as readonly string[]).includes(run.status);
}

/** Polls an agent run until it succeeds, fails or needs input. */
export function useAgentRun(runId: string | null | undefined) {
  return useQuery({
    queryKey: ["agent-run", runId],
    enabled: !!runId,
    queryFn: () =>
      unwrap<AgentRun>(
        api.GET("/api/v1/agent-runs/{run_id}", { params: { path: { run_id: runId as string } } }),
      ),
    refetchInterval: (q) => (isSettled(q.state.data) ? false : RUN_POLL_MS),
  });
}

const STEP_TEXT: Record<string, string> = {
  extract_text: "Reading your resume…",
  extract_structured_resume: "Reading your resume…",
  extract_structured_linkedin: "Reading your LinkedIn…",
  merge_sources: "Merging with LinkedIn…",
  compute_skill_evidence: "Finding your skills…",
  detect_conflicts: "Checking for differences…",
  embed_profile: "Saving your profile…",
  save_version: "Saving your profile…",
};

export function stepText(run: AgentRun | undefined, fallback = "Starting…"): string {
  return (run?.step && STEP_TEXT[run.step]) || fallback;
}

/** Polls a run outside React until it settles (for mutations that resume a run). */
export async function waitForRun(
  runId: string,
  { intervalMs = RUN_POLL_MS, maxWaitMs = 120_000 } = {},
): Promise<AgentRun> {
  const deadline = Date.now() + maxWaitMs;
  for (;;) {
    const run = await unwrap<AgentRun>(
      api.GET("/api/v1/agent-runs/{run_id}", { params: { path: { run_id: runId } } }),
    );
    if (isSettled(run)) return run;
    if (Date.now() > deadline) throw new Error("This is taking longer than usual. Try again.");
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}
