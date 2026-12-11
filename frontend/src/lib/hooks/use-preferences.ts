"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Me, Preferences, PreferencesIn, ThresholdPreview } from "@/lib/api/types";

import { meKey } from "./use-me";

export const preferencesKey = ["preferences"] as const;

export function usePreferences() {
  return useQuery({
    queryKey: preferencesKey,
    queryFn: () => unwrap<Preferences>(api.GET("/api/v1/preferences")),
  });
}

export function useSavePreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: PreferencesIn) =>
      unwrap<Preferences>(api.PUT("/api/v1/preferences", { body })),
    onSuccess: (prefs) => qc.setQueryData(preferencesKey, prefs),
  });
}

export function useAgentAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (
      action: { kind: "activate" } | { kind: "pause"; days?: number } | { kind: "resume" },
    ) => {
      if (action.kind === "activate") return unwrap<Me>(api.POST("/api/v1/agent/activate"));
      if (action.kind === "pause")
        return unwrap<Me>(api.POST("/api/v1/agent/pause", { body: { days: action.days ?? null } }));
      return unwrap<Me>(api.POST("/api/v1/agent/resume"));
    },
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}

export function useAdvanceOnboarding() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (step: "profile" | "preferences") =>
      unwrap<Me>(api.PATCH("/api/v1/me", { body: { onboarding_step: step } })),
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}

/** "Last week you'd have got ~N jobs a day" for a match bar (deterministic estimate). */
export function useThresholdPreview(threshold: number) {
  return useQuery({
    queryKey: [...preferencesKey, "threshold-preview", threshold],
    queryFn: () =>
      unwrap<ThresholdPreview>(
        api.GET("/api/v1/preferences/threshold-preview", { params: { query: { threshold } } }),
      ),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    retry: false,
  });
}
