"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { SkillGaps } from "@/lib/api/types";

export const skillGapsKey = ["insights", "skill-gaps"] as const;

/** This week's skill gaps. Computed once a week on the server, so no polling. */
export function useSkillGaps() {
  return useQuery({
    queryKey: skillGapsKey,
    queryFn: () => unwrap<SkillGaps>(api.GET("/api/v1/insights/skill-gaps")),
    staleTime: 60 * 60 * 1000,
  });
}
