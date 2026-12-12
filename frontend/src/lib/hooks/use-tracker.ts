"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { MatchCard, MatchStatusIn, Tracker } from "@/lib/api/types";

import { matchesKey } from "./use-matches";

export const trackerKey = [...matchesKey, "tracker"] as const;

export function useTracker() {
  return useQuery({
    queryKey: trackerKey,
    queryFn: () => unwrap<Tracker>(api.GET("/api/v1/matches/tracker")),
  });
}

/** Pure: the board after moving one card to another column (optimistic update). */
export function moveCard(board: Tracker, cardId: string, toColumn: string): Tracker {
  const card = board.columns.flatMap((c) => c.items).find((c) => c.id === cardId);
  if (!card) return board;
  const target = board.columns.find((c) => c.id === toColumn);
  if (!target) return board;
  const moved = { ...card, status: target.move_to as typeof card.status, nudge: null };
  return {
    ...board,
    nudges: board.nudges - (card.nudge ? 1 : 0),
    columns: board.columns.map((c) => ({
      ...c,
      items:
        c.id === toColumn
          ? [moved, ...c.items.filter((i) => i.id !== cardId)]
          : c.items.filter((i) => i.id !== cardId),
    })),
  };
}

export function useMoveCard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; column: string; status: MatchStatusIn }) =>
      unwrap<MatchCard>(
        api.POST("/api/v1/matches/{match_id}/status", {
          params: { path: { match_id: id } },
          body: { status },
        }),
      ),
    onMutate: async ({ id, column }) => {
      await qc.cancelQueries({ queryKey: trackerKey });
      const before = qc.getQueryData<Tracker>(trackerKey);
      if (before) qc.setQueryData(trackerKey, moveCard(before, id, column));
      return { before };
    },
    onError: (_e, _v, ctx) => {
      if (ctx?.before) qc.setQueryData(trackerKey, ctx.before);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: matchesKey }),
  });
}

export function useDismissNudge() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.POST("/api/v1/matches/{match_id}/nudge/dismiss", {
          params: { path: { match_id: id } },
        }),
      ),
    onSettled: () => qc.invalidateQueries({ queryKey: trackerKey }),
  });
}
