"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Learning, Suggestion } from "@/lib/api/types";

import { preferencesKey } from "./use-preferences";

export const learningKey = ["learning"] as const;
export const suggestionsKey = ["suggestions"] as const;

export function useLearning() {
  return useQuery({
    queryKey: learningKey,
    queryFn: () => unwrap<Learning>(api.GET("/api/v1/learning")),
  });
}

export function useResetLearning() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/v1/learning")),
    onSuccess: () => qc.invalidateQueries({ queryKey: learningKey }),
  });
}

export function useSuggestions() {
  return useQuery({
    queryKey: suggestionsKey,
    queryFn: () =>
      unwrap<Suggestion[]>(
        api.GET("/api/v1/suggestions", { params: { query: { status: "pending" } } }),
      ),
  });
}

export function useDecideSuggestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, accept }: { id: string; accept: boolean }) =>
      unwrap<Suggestion>(
        accept
          ? api.POST("/api/v1/suggestions/{suggestion_id}/accept", {
              params: { path: { suggestion_id: id } },
            })
          : api.POST("/api/v1/suggestions/{suggestion_id}/dismiss", {
              params: { path: { suggestion_id: id } },
            }),
      ),
    onSuccess: (s) => {
      qc.setQueryData<Suggestion[]>(suggestionsKey, (list) => list?.filter((x) => x.id !== s.id));
      if (s.status === "accepted") void qc.invalidateQueries({ queryKey: preferencesKey });
    },
  });
}
