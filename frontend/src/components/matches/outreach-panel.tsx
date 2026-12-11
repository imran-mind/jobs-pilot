"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Outreach } from "@/lib/api/types";
import { useDraftOutreach, useOutreach } from "@/lib/hooks/use-outreach";
import { usePreferences } from "@/lib/hooks/use-preferences";

export const NEVER_SENDS_NOTE =
  "Drafts only. We never send anything; copy what you like and send it yourself.";
export const FAILED_NOTE =
  "We couldn't write this one without stretching the truth, so there's no draft. Try again later or write your own.";

export type OutreachState = "loading" | "off" | "none" | "drafting" | "ready" | "failed" | "error";

export function outreachState(
  enabled: boolean | undefined,
  draft: Outreach | null | undefined,
  starting = false,
): OutreachState {
  if (enabled === undefined) return "loading";
  if (!enabled) return "off";
  if (starting) return "drafting";
  if (draft === undefined) return "loading";
  if (draft === null) return "none";
  if (draft.status === "pending") return "drafting";
  return draft.status;
}

export function OutreachPanel({ matchId }: { matchId: string }) {
  const prefs = usePreferences();
  const enabled = prefs.data?.outreach_drafts_enabled;
  const draft = useOutreach(matchId, enabled === true);
  const request = useDraftOutreach(matchId);
  const state = draft.isError ? "error" : outreachState(enabled, draft.data, request.isPending);

  return (
    <section
      aria-labelledby="outreach-heading"
      className="flex flex-col gap-4 rounded-lg border p-5"
    >
      <h2 id="outreach-heading" className="text-[18px] font-semibold">
        Cover letter and LinkedIn note
      </h2>

      {state === "loading" ? <Skeleton className="h-16 w-full" /> : null}

      {state === "off" ? (
        <p className="text-muted-foreground text-[15px]">
          Turn on drafts in{" "}
          <Link href="/settings/preferences" className="underline underline-offset-4">
            preferences
          </Link>{" "}
          to get a short cover letter and LinkedIn note for this job.
        </p>
      ) : null}

      {state === "none" ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-muted-foreground text-[15px]">
            A short cover letter and a LinkedIn note under 300 characters, built only from your real
            experience.
          </p>
          <Button onClick={() => request.mutate()}>Draft cover letter and note</Button>
        </div>
      ) : null}

      {state === "drafting" ? (
        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          <p className="text-[15px]">Drafting from your profile…</p>
          <Skeleton className="h-16 w-full" />
        </div>
      ) : null}

      {state === "failed" ? (
        <div className="flex flex-col items-start gap-3">
          <p className="bg-gap-muted rounded-md px-4 py-3 text-[15px]">{FAILED_NOTE}</p>
          <Button variant="outline" onClick={() => request.mutate()}>
            Try again
          </Button>
        </div>
      ) : null}

      {state === "error" ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-[15px]">Something went wrong. Please try again.</p>
          <Button variant="outline" onClick={() => request.mutate()}>
            Try again
          </Button>
        </div>
      ) : null}

      {state === "ready" && draft.data ? <DraftView draft={draft.data} /> : null}

      {request.isError && state !== "error" ? (
        <p role="alert" className="text-destructive text-[13px]">
          {request.error.message}
        </p>
      ) : null}
    </section>
  );
}

function DraftView({ draft }: { draft: Outreach }) {
  return (
    <div className="flex flex-col gap-5">
      <CopyBlock label="Cover letter" text={draft.cover_letter ?? ""} />
      <CopyBlock
        label="LinkedIn note"
        text={draft.linkedin_message ?? ""}
        meta={`${draft.message_chars ?? 0}/300 characters`}
      />
      <p className="text-muted-foreground text-[13px]">{NEVER_SENDS_NOTE}</p>
    </div>
  );
}

export function CopyBlock({ label, text, meta }: { label: string; text: string; meta?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-[15px] font-semibold">{label}</h3>
        <div className="flex items-center gap-3">
          {meta ? <span className="text-muted-foreground text-[13px]">{meta}</span> : null}
          <Button
            variant="outline"
            size="sm"
            aria-label={`Copy ${label.toLowerCase()}`}
            onClick={copy}
          >
            {copied ? "Copied" : "Copy"}
          </Button>
        </div>
      </div>
      <p
        data-testid={`outreach-${label.toLowerCase().replace(/\s+/g, "-")}`}
        className="bg-muted/40 rounded-md px-4 py-3 text-[15px] whitespace-pre-line"
      >
        {text}
      </p>
    </div>
  );
}
