"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, unwrap } from "@/lib/api/client";
import type { TailoredResume } from "@/lib/api/types";
import { RUN_POLL_MS } from "@/lib/constants";

import { matchesKey } from "./use-matches";

export const tailoredKey = (matchId: string) => [...matchesKey, "tailored", matchId] as const;

/** The match's tailored resume, or null before the first Generate. Polls while pending. */
export function useTailoredResume(matchId: string) {
  return useQuery({
    queryKey: tailoredKey(matchId),
    queryFn: async () => {
      try {
        return await unwrap<TailoredResume>(
          api.GET("/api/v1/matches/{match_id}/tailored-resume", {
            params: { path: { match_id: matchId } },
          }),
        );
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null;
        throw e;
      }
    },
    refetchInterval: (q) => (q.state.data?.status === "pending" ? RUN_POLL_MS : false),
  });
}

export function useGenerateTailoredResume(matchId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap<TailoredResume>(
        api.POST("/api/v1/matches/{match_id}/tailored-resume", {
          params: { path: { match_id: matchId } },
        }),
      ),
    onSuccess: (resume) => qc.setQueryData(tailoredKey(matchId), resume),
  });
}

export function resumeFileUrl(matchId: string, format: "pdf" | "docx"): string {
  return `/api/v1/matches/${encodeURIComponent(matchId)}/tailored-resume/file?format=${format}`;
}
