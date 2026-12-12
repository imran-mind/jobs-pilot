"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Feedback, FeedbackIn, MatchDetail } from "@/lib/api/types";

import { learningKey, suggestionsKey } from "./use-learning";
import { matchesKey } from "./use-matches";

export function useSendFeedback() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: FeedbackIn) => unwrap<Feedback>(api.POST("/api/v1/feedback", { body })),
    onSuccess: (fb) => {
      qc.setQueryData<MatchDetail>([...matchesKey, "detail", fb.match_id], (d) =>
        d && !d.feedback.includes(fb.kind) ? { ...d, feedback: [...d.feedback, fb.kind] } : d,
      );
      void qc.invalidateQueries({ queryKey: matchesKey });
      // Every verdict can teach the agent something new (S66).
      void qc.invalidateQueries({ queryKey: learningKey });
      void qc.invalidateQueries({ queryKey: suggestionsKey });
    },
  });
}
