"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";

import type { ThanksKind } from "./thanks-kind";

const COPY: Record<ThanksKind, { title: string; body: string }> = {
  good_fit: {
    title: "Thanks, noted as a good fit",
    body: "We'll look for more jobs like this one.",
  },
  not_for_me: {
    title: "Thanks, we won't send this one again",
    body: "Want to tell us why? It helps the next digest.",
  },
  applied: {
    title: "Nice. Marked as applied",
    body: "Good luck. You'll find it under Applied in your matches.",
  },
  paused: {
    title: "Paused for a week",
    body: "Your digests start again by themselves in 7 days. Resume any time in Settings.",
  },
  unsubscribed: {
    title: "Digests paused",
    body: "You won't get any more digests until you resume them in Settings.",
  },
  expired: {
    title: "This link has expired",
    body: "Email links work for 14 days. Open your matches to do this from the app.",
  },
  invalid: {
    title: "This link isn't valid",
    body: "Open your matches to do this from the app.",
  },
};

export const REASONS = [
  { value: "too_junior", label: "Too junior" },
  { value: "too_senior", label: "Too senior" },
  { value: "wrong_stack", label: "Wrong stack" },
  { value: "wrong_location", label: "Wrong location" },
  { value: "company", label: "Company" },
  { value: "salary", label: "Salary" },
  { value: "other", label: "Something else" },
] as const;

type Reason = (typeof REASONS)[number]["value"];

export function FeedbackThanks({ kind, token }: { kind: ThanksKind; token?: string }) {
  const { title, body } = COPY[kind];
  const [sent, setSent] = useState<Reason | null>(null);
  const [error, setError] = useState(false);

  async function sendReason(reason: Reason) {
    if (!token) return;
    setError(false);
    const res = await api.POST("/api/v1/feedback/email/reason", { body: { token, reason } });
    if (res.error) setError(true);
    else setSent(reason);
  }

  return (
    <main className="mx-auto flex w-full max-w-lg flex-1 flex-col gap-4 px-4 py-16">
      <p className="font-semibold tracking-tight">JobPilot</p>
      <h1 className="text-[28px] leading-tight font-semibold tracking-tight">{title}</h1>
      {!(kind === "not_for_me" && (sent || !token)) && (
        <p className="text-muted-foreground text-[15px]">{body}</p>
      )}
      {kind === "not_for_me" && token && !sent && (
        <div role="group" aria-label="Why not" className="flex flex-wrap gap-2">
          {REASONS.map((r) => (
            <Button key={r.value} variant="outline" size="sm" onClick={() => sendReason(r.value)}>
              {r.label}
            </Button>
          ))}
        </div>
      )}
      {sent && <p className="text-[15px]">Got it, thanks.</p>}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          Couldn&apos;t save that. The link may have expired.
        </p>
      )}
      <p className="mt-4 text-[15px]">
        <Link href="/matches" className="underline underline-offset-4">
          Open your matches
        </Link>
      </p>
    </main>
  );
}
