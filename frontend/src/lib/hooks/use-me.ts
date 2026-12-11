"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Me } from "@/lib/api/types";

export const meKey = ["me"] as const;

export function useMe(options: { redirectOn401?: boolean } = {}) {
  return useQuery({
    queryKey: meKey,
    queryFn: () => unwrap<Me>(api.GET("/api/v1/me")),
    retry: false,
    meta: { redirectOn401: options.redirectOn401 ?? true },
  });
}

export function onboardingPath(me: Pick<Me, "onboarding_step">): string {
  return me.onboarding_step === "done" ? "/matches" : `/onboarding/${me.onboarding_step}`;
}

export function useSignOut() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/auth/sign-out")),
    onSettled: () => {
      qc.clear();
      // Full navigation so no cached user data survives sign-out.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign("/sign-in");
    },
  });
}

export function useUpdateMe() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name?: string | null; timezone?: string }) =>
      unwrap<Me>(api.PATCH("/api/v1/me", { body })),
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}
