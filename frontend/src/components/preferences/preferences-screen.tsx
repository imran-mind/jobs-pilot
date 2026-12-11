"use client";

import { useState } from "react";

import { ErrorMessage } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import type { PreferencesIn } from "@/lib/api/types";
import { useMe, useUpdateMe } from "@/lib/hooks/use-me";
import { useAgentAction, usePreferences, useSavePreferences } from "@/lib/hooks/use-preferences";

import { PreferencesForm } from "./preferences-form";

function errorText(err: unknown): string {
  if (err instanceof ApiError && err.code !== "http_error") return err.message;
  return "Something went wrong. Check your connection and try again.";
}

/**
 * Onboarding: saves, then activates the agent ("Start my agent").
 * Settings: saves only.
 */
export function PreferencesScreen({
  mode,
  onBack,
  onDone,
}: {
  mode: "onboarding" | "settings";
  onBack?: () => void;
  onDone: () => void;
}) {
  const me = useMe();
  const prefs = usePreferences();
  const save = useSavePreferences();
  const updateMe = useUpdateMe();
  const agent = useAgentAction();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  if (me.isPending || prefs.isPending) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading preferences">
        <Skeleton className="h-10 w-1/2" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (me.isError || prefs.isError) {
    return (
      <ErrorMessage onRetry={() => void prefs.refetch()}>
        We couldn&apos;t load your preferences.
      </ErrorMessage>
    );
  }

  async function onSubmit(body: PreferencesIn, timezone: string) {
    setError(null);
    setSaved(false);
    try {
      if (me.data && timezone !== me.data.timezone) await updateMe.mutateAsync({ timezone });
      await save.mutateAsync(body);
      if (mode === "onboarding") await agent.mutateAsync({ kind: "activate" });
      setSaved(true);
      onDone();
    } catch (err) {
      setError(errorText(err));
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-[32px] font-semibold tracking-tight">
        {mode === "onboarding" ? "What are you looking for?" : "Preferences"}
      </h1>
      <PreferencesForm
        initial={prefs.data}
        timezone={me.data.timezone}
        submitLabel={mode === "onboarding" ? "Start my agent" : "Save preferences"}
        submitting={save.isPending || agent.isPending || updateMe.isPending}
        error={error}
        onBack={onBack}
        onSubmit={onSubmit}
      />
      {saved && mode === "settings" && (
        <p role="status" className="text-muted-foreground text-[13px]">
          Saved.
        </p>
      )}
    </div>
  );
}
