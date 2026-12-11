"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";

export const EXPORT_URL = "/api/v1/me/export";

/** Deletes the account and everything in it, then leaves with a full navigation. */
export function useDeleteAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE("/api/v1/me")),
    onSuccess: () => {
      qc.clear();
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/sign-in");
    },
  });
}
