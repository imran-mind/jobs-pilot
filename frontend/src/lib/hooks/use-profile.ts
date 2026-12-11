"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, unwrap } from "@/lib/api/client";
import type { ExperienceIn, Profile } from "@/lib/api/types";

export const profileKey = ["profile"] as const;

export function useProfile() {
  return useQuery({
    queryKey: profileKey,
    queryFn: () => unwrap<Profile>(api.GET("/api/v1/profile")),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 1,
  });
}

export function useBuildProfile() {
  return useMutation({
    mutationFn: () => unwrap<{ run_id: string }>(api.POST("/api/v1/profile/build")),
  });
}

export function useResolveConflict() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { conflict_id: string; value: string | null }) =>
      unwrap<{ run_id?: string | null; version?: number | null }>(
        api.POST("/api/v1/profile/conflicts/resolve", { body: { resolutions: [vars] } }),
      ),
    onSuccess: (res) => {
      // A resumed run saves the profile in the background; the caller polls it.
      if (!res.run_id) void qc.invalidateQueries({ queryKey: profileKey });
    },
  });
}

function useProfileMutation<V>(fn: (vars: V) => Promise<Profile>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (profile) => qc.setQueryData(profileKey, profile),
  });
}

export type ProfilePatch = {
  headline?: string | null;
  summary?: string | null;
  seniority?: Profile["seniority"];
  domains?: string[];
  name?: string | null;
  location?: string | null;
};

export function usePatchProfile() {
  return useProfileMutation((body: ProfilePatch) =>
    unwrap<Profile>(api.PATCH("/api/v1/profile", { body })),
  );
}

export function useAddExperience() {
  return useProfileMutation((body: ExperienceIn) =>
    unwrap<Profile>(api.POST("/api/v1/profile/experiences", { body })),
  );
}

export function useEditExperience() {
  return useProfileMutation(({ id, body }: { id: string; body: Partial<ExperienceIn> }) =>
    unwrap<Profile>(
      api.PATCH("/api/v1/profile/experiences/{exp_id}", { params: { path: { exp_id: id } }, body }),
    ),
  );
}

export function useDeleteExperience() {
  return useProfileMutation((id: string) =>
    unwrap<Profile>(
      api.DELETE("/api/v1/profile/experiences/{exp_id}", { params: { path: { exp_id: id } } }),
    ),
  );
}

/** Optimistic skill add/remove with rollback on error. */
export function useSkillMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vars: { op: "add"; name: string } | { op: "remove"; id: string }) =>
      vars.op === "add"
        ? unwrap<Profile>(api.POST("/api/v1/profile/skills", { body: { name: vars.name } }))
        : unwrap<Profile>(
            api.DELETE("/api/v1/profile/skills/{skill_id}", {
              params: { path: { skill_id: vars.id } },
            }),
          ),
    onMutate: async (vars) => {
      await qc.cancelQueries({ queryKey: profileKey });
      const previous = qc.getQueryData<Profile>(profileKey);
      if (previous) {
        const skills =
          vars.op === "add"
            ? [
                ...previous.skills,
                {
                  id: `pending_${vars.name}`,
                  name: vars.name,
                  canonical: vars.name.toLowerCase(),
                  years_used: 0,
                  last_used: null,
                  evidence: [],
                  user_added: true,
                },
              ]
            : previous.skills.filter((s) => s.id !== vars.id);
        qc.setQueryData<Profile>(profileKey, { ...previous, skills });
      }
      return { previous };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.previous) qc.setQueryData(profileKey, ctx.previous);
    },
    onSuccess: (profile) => qc.setQueryData(profileKey, profile),
  });
}
