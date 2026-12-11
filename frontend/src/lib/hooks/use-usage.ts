"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Usage } from "@/lib/api/types";

export function useUsage() {
  return useQuery({
    queryKey: ["usage", "month"],
    queryFn: () =>
      unwrap<Usage>(api.GET("/api/v1/usage", { params: { query: { range: "month" } } })),
  });
}
