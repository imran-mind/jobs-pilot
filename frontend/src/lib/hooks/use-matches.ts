"use client";

import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type {
  MatchCard,
  MatchDetail,
  MatchPage,
  MatchStats,
  MatchStatus,
  MatchStatusIn,
} from "@/lib/api/types";

export const matchesKey = ["matches"] as const;

export type MatchFilter = "all" | "new" | "saved" | "applied";

/** Tabs map to API filters. All/New are today's matches; Saved/Applied are any day. */
export const FILTERS: Record<
  MatchFilter,
  { label: string; date?: "today"; status: MatchStatus[] }
> = {
  all: { label: "All", date: "today", status: ["new", "sent", "saved", "applied"] },
  new: { label: "New", date: "today", status: ["new", "sent"] },
  saved: { label: "Saved", status: ["saved"] },
  applied: { label: "Applied", status: ["applied"] },
};

export function useMatches(filter: MatchFilter) {
  const f = FILTERS[filter];
  return useQuery({
    queryKey: [...matchesKey, "list", filter],
    queryFn: () =>
      unwrap<MatchPage>(
        api.GET("/api/v1/matches", {
          params: { query: { date: f.date, status: f.status, limit: 50 } },
        }),
      ),
  });
}

export function useMatchDetail(matchId: string, options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: [...matchesKey, "detail", matchId],
    queryFn: () =>
      unwrap<MatchDetail>(
        api.GET("/api/v1/matches/{match_id}", { params: { path: { match_id: matchId } } }),
      ),
    enabled: options.enabled ?? true,
  });
}

export function useMatchStats() {
  return useQuery({
    queryKey: [...matchesKey, "stats"],
    queryFn: () =>
      unwrap<MatchStats>(
        api.GET("/api/v1/matches/stats", { params: { query: { range: "week" } } }),
      ),
  });
}

function patchStatus<T extends { id: string; status: MatchStatus }>(
  item: T,
  id: string,
  status: MatchStatus,
): T {
  return item.id === id ? { ...item, status } : item;
}

/** Optimistic: every cached list/detail shows the new status at once; rolls back on error. */
export function useSetMatchStatus() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: MatchStatusIn }) =>
      unwrap<MatchCard>(
        api.POST("/api/v1/matches/{match_id}/status", {
          params: { path: { match_id: id } },
          body: { status },
        }),
      ),
    onMutate: async ({ id, status }) => {
      await qc.cancelQueries({ queryKey: matchesKey });
      const snapshot = qc.getQueriesData({ queryKey: matchesKey });
      const optimistic: MatchStatus = status === "new" ? "sent" : status;
      qc.setQueriesData<MatchPage>({ queryKey: [...matchesKey, "list"] }, (page) =>
        page ? { ...page, items: page.items.map((c) => patchStatus(c, id, optimistic)) } : page,
      );
      qc.setQueryData<MatchDetail>([...matchesKey, "detail", id], (d) =>
        d ? { ...d, status: optimistic } : d,
      );
      return { snapshot };
    },
    onError: (_err, _vars, ctx) => {
      ctx?.snapshot.forEach(([key, data]: [QueryKey, unknown]) => qc.setQueryData(key, data));
    },
    onSettled: async () => {
      await qc.invalidateQueries({ queryKey: matchesKey });
      await qc.invalidateQueries({ queryKey: ["digests"] });
    },
  });
}
