"use client";

import { useQuery } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { DigestDetail, DigestPage } from "@/lib/api/types";

export const digestsKey = ["digests"] as const;

export function useDigests() {
  return useQuery({
    queryKey: digestsKey,
    queryFn: () =>
      unwrap<DigestPage>(api.GET("/api/v1/digests", { params: { query: { limit: 50 } } })),
  });
}

export function useDigest(digestId: string) {
  return useQuery({
    queryKey: [...digestsKey, digestId],
    queryFn: () =>
      unwrap<DigestDetail>(
        api.GET("/api/v1/digests/{digest_id}", { params: { path: { digest_id: digestId } } }),
      ),
  });
}
