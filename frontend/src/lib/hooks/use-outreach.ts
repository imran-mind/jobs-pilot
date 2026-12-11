"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, unwrap } from "@/lib/api/client";
import type { Outreach } from "@/lib/api/types";
import { RUN_POLL_MS } from "@/lib/constants";

import { matchesKey } from "./use-matches";

export const outreachKey = (matchId: string) => [...matchesKey, "outreach", matchId] as const;

/** The match's cover letter + LinkedIn note, or null before the first Draft. Polls while pending. */
export function useOutreach(matchId: string, enabled = true) {
  return useQuery({
    queryKey: outreachKey(matchId),
    enabled,
    queryFn: async () => {
      try {
        return await unwrap<Outreach>(
          api.GET("/api/v1/matches/{match_id}/outreach", {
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

export function useDraftOutreach(matchId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap<Outreach>(
        api.POST("/api/v1/matches/{match_id}/outreach", {
          params: { path: { match_id: matchId } },
        }),
      ),
    onSuccess: (draft) => qc.setQueryData(outreachKey(matchId), draft),
  });
}
