"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { REASONS } from "@/components/feedback/thanks";
import { OutreachPanel } from "@/components/matches/outreach-panel";
import { TailoredResumePanel } from "@/components/matches/tailored-resume-panel";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import type { FeedbackKind, FeedbackReason, MatchDetail as MatchDetailData } from "@/lib/api/types";
import { jobMetaLine, relativeTime } from "@/lib/format";
import { useSendFeedback } from "@/lib/hooks/use-feedback";
import { useMatchDetail, useSetMatchStatus } from "@/lib/hooks/use-matches";

const SOURCES: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  adzuna: "Adzuna",
  fixtures: "Test board",
};

export function sourceLabel(source: string): string {
  if (source === "user_submitted") return "added by you";
  return `via ${SOURCES[source] ?? source}`;
}

type Requirement = MatchDetailData["requirements"][number];

export const REQUIREMENT_MARKERS: Record<
  Requirement["status"],
  { symbol: string; label: string; className: string }
> = {
  met: { symbol: "✓", label: "Met", className: "text-fit" },
  partial: { symbol: "~", label: "Partly met", className: "text-gap" },
  missing: { symbol: "–", label: "Missing", className: "text-muted-foreground" },
};

/** Rows for "N% match, and why". Location/salary come from the hard filters. */
export function breakdownRows(m: MatchDetailData): { label: string; value: string }[] {
  const rows = [
    { label: "Skills", value: `${m.breakdown.skills}%` },
    { label: "Seniority", value: `${m.breakdown.seniority}%` },
    { label: "Domain", value: `${m.breakdown.domain}%` },
  ];
  const where = ["location", "work_mode", "salary"]
    .filter((k) => k in m.filters)
    .map((k) => m.filters[k]);
  const failed = Object.keys(m.filters).filter((k) => m.filters[k] === "fail");
  if (failed.length) {
    rows.push({
      label: "Your filters",
      value: `Outside: ${failed.map((k) => m.filter_notes[k] ?? k.replace("_", " ")).join("; ")}`,
    });
  } else if (where.length) {
    const unknown = where.includes("unknown");
    const note = m.filter_notes.salary ?? m.filter_notes.location;
    rows.push({
      label: "Location / salary",
      value: unknown ? (note ?? "Fits, salary not listed") : "Fits your filters",
    });
  }
  return rows;
}

export function MatchDetail({ matchId, now }: { matchId: string; now?: Date }) {
  const detail = useMatchDetail(matchId);
  const setStatus = useSetMatchStatus();

  if (detail.isPending) {
    return (
      <div aria-busy="true" aria-label="Loading job" className="flex flex-col gap-4">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (detail.isError) {
    const missing = detail.error instanceof ApiError && detail.error.status === 404;
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p className="text-[15px]">
          {missing ? "We couldn't find this match." : "We couldn't load this job."}
        </p>
        {missing ? (
          <Link href="/matches" className="underline underline-offset-4">
            All matches
          </Link>
        ) : (
          <Button variant="outline" onClick={() => detail.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const m = detail.data;
  const saved = m.status === "saved";
  const meta = [jobMetaLine(m.job)];
  if (m.job.posted_at) meta.push(relativeTime(m.job.posted_at, now));
  meta.push(sourceLabel(m.job.source));

  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-8">
      <Link
        href="/matches"
        className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center gap-1 text-[15px]"
      >
        <ArrowLeft aria-hidden="true" className="size-4" /> All matches
      </Link>

      <header className="flex flex-col gap-3">
        <h1 className="text-[32px] leading-tight font-semibold tracking-tight">{m.job.title}</h1>
        <p className="text-muted-foreground text-[15px]">{meta.join(" · ")}</p>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            aria-pressed={saved}
            onClick={() => setStatus.mutate({ id: m.id, status: saved ? "new" : "saved" })}
          >
            {saved ? "Saved" : "Save"}
          </Button>
          <Button asChild>
            <a href={m.job.apply_url} target="_blank" rel="noopener noreferrer">
              Apply on company site<span className="sr-only"> (opens in a new tab)</span>
            </a>
          </Button>
        </div>
      </header>

      <section aria-labelledby="why-heading" className="flex flex-col gap-3">
        <h2 id="why-heading" className="text-[18px] font-semibold">
          {m.score}% match, and why
        </h2>
        <dl className="flex flex-col divide-y rounded-lg border">
          {breakdownRows(m).map((r) => (
            <div key={r.label} className="flex justify-between gap-4 px-4 py-3 text-[15px]">
              <dt className="text-muted-foreground">{r.label}</dt>
              <dd className="text-right font-medium">{r.value}</dd>
            </div>
          ))}
        </dl>
        {m.why_fits.length ? (
          <ul className="flex flex-col gap-1 text-[15px]">
            {m.why_fits.map((l) => (
              <li key={l} className="flex gap-2">
                <span aria-hidden="true" className="text-fit">
                  ✓
                </span>
                {l}
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      {m.requirements.length ? (
        <section aria-labelledby="asks-heading" className="flex flex-col gap-3">
          <h2 id="asks-heading" className="text-[18px] font-semibold">
            What they ask for
          </h2>
          <ul className="flex flex-col gap-2">
            {m.requirements.map((r) => {
              const marker = REQUIREMENT_MARKERS[r.status];
              return (
                <li key={r.text} className="flex gap-3 text-[15px]">
                  <span
                    aria-hidden="true"
                    className={`w-4 shrink-0 font-semibold ${marker.className}`}
                  >
                    {marker.symbol}
                  </span>
                  <span className="flex-1">
                    {r.text}
                    {r.kind === "nice" ? (
                      <span className="text-muted-foreground"> (nice to have)</span>
                    ) : null}
                  </span>
                  <span className={`text-[13px] ${marker.className}`}>{marker.label}</span>
                </li>
              );
            })}
          </ul>
        </section>
      ) : null}

      <FeedbackBlock match={m} />

      <TailoredResumePanel matchId={m.id} />

      <OutreachPanel matchId={m.id} />
    </div>
  );
}

function FeedbackBlock({ match }: { match: MatchDetailData }) {
  const send = useSendFeedback();
  const [reason, setReason] = useState<FeedbackReason | null>(null);
  const [picked, setPicked] = useState<FeedbackKind | null>(null);
  const good = picked === "good_fit" || match.feedback.includes("good_fit");
  const notForMe = picked === "not_for_me" || match.feedback.includes("not_for_me");
  const pick = (kind: FeedbackKind) =>
    send.mutate({ match_id: match.id, kind }, { onSuccess: () => setPicked(kind) });

  return (
    <section aria-labelledby="pick-heading" className="flex flex-col gap-3">
      <h2 id="pick-heading" className="text-[18px] font-semibold">
        Was this a good pick?
      </h2>
      <div className="flex flex-wrap gap-2">
        <Button
          variant="outline"
          aria-pressed={good}
          disabled={send.isPending}
          onClick={() => pick("good_fit")}
        >
          Good fit
        </Button>
        <Button
          variant="outline"
          aria-pressed={notForMe}
          disabled={send.isPending}
          onClick={() => pick("not_for_me")}
        >
          Not for me
        </Button>
      </div>
      {good ? <p className="text-[15px]">Thanks, noted as a good fit.</p> : null}
      {notForMe ? (
        reason ? (
          <p className="text-[15px]">Got it, thanks.</p>
        ) : (
          <div className="flex flex-col gap-2">
            <p className="text-muted-foreground text-[15px]">Noted. Want to say why? (optional)</p>
            <div role="group" aria-label="Why not" className="flex flex-wrap gap-2">
              {REASONS.map((r) => (
                <Button
                  key={r.value}
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    send.mutate(
                      { match_id: match.id, kind: "not_for_me", reason: r.value },
                      { onSuccess: () => setReason(r.value) },
                    )
                  }
                >
                  {r.label}
                </Button>
              ))}
            </div>
          </div>
        )
      ) : null}
      {send.isError ? (
        <p role="alert" className="text-destructive text-[13px]">
          Couldn&apos;t save that. Please try again.
        </p>
      ) : null}
    </section>
  );
}
