"use client";

import { useMutation } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { Schemas } from "@/lib/api/types";

export type SubmitJobIn = Schemas["SubmitJobIn"];
export type SubmitJobOut = Schemas["SubmitJobOut"];

export function useSubmitJob() {
  return useMutation({
    mutationFn: (body: SubmitJobIn) =>
      unwrap<SubmitJobOut>(api.POST("/api/v1/jobs/submit", { body })),
  });
}
