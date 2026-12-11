"use client";

import { useMutation } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";

export function useRequestOtp() {
  return useMutation({
    mutationFn: (email: string) =>
      unwrap(api.POST("/api/v1/auth/otp/request", { body: { email } })),
  });
}

export function useVerifyOtp() {
  return useMutation({
    mutationFn: (vars: { email: string; code: string }) =>
      unwrap<{ next: string }>(api.POST("/api/v1/auth/otp/verify", { body: vars })),
  });
}
