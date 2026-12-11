"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { MatchCard } from "@/components/matches/match-card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import type { Digest } from "@/lib/api/types";
import { formatLocalDate } from "@/lib/format";
import { useDigest, useDigests } from "@/lib/hooks/use-digests";
import { useSetMatchStatus } from "@/lib/hooks/use-matches";

export function statusLabel(d: Pick<Digest, "status" | "match_count">): string {
  switch (d.status) {
    case "sent":
      return `Sent · ${d.match_count} ${d.match_count === 1 ? "job" : "jobs"}`;
    case "skipped_empty":
      return "Nothing cleared your bar";
    case "failed":
      return "Failed to send";
    default:
      return "Sending…";
  }
}

export function checkedLine(d: Pick<Digest, "jobs_checked" | "threshold">): string {
  const checked = `${d.jobs_checked.toLocaleString("en-US")} jobs checked`;
  return d.threshold != null ? `${checked} · ${d.threshold}% bar` : checked;
}

export function DigestHistory() {
  const digests = useDigests();
  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-[32px] font-semibold tracking-tight">Digest history</h1>
        <p className="text-muted-foreground text-[15px]">
          Every email we sent, and what was in it.
        </p>
      </header>
      {digests.isPending ? (
        <div aria-busy="true" aria-label="Loading digests" className="flex flex-col gap-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : digests.isError ? (
        <div role="alert" className="flex flex-col items-start gap-3 rounded-lg border p-5">
          <p className="text-[15px]">We couldn&apos;t load your digests.</p>
          <Button variant="outline" onClick={() => digests.refetch()}>
            Try again
          </Button>
        </div>
      ) : digests.data.items.length === 0 ? (
        <div className="rounded-lg border p-5 text-[15px]">
          No digests yet. Your first one arrives at your next delivery time.{" "}
          <Link href="/settings" className="underline underline-offset-4">
            Check your schedule
          </Link>
        </div>
      ) : (
        <ul aria-label="Digests" className="flex flex-col divide-y rounded-lg border">
          {digests.data.items.map((d) => (
            <li key={d.id}>
              <DigestRow digest={d} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function DigestRow({ digest }: { digest: Digest }) {
  const body = (
    <>
      <span className="flex flex-col">
        <span className="text-[15px] font-medium">{formatLocalDate(digest.digest_date)}</span>
        <span className="text-muted-foreground text-[13px]">{checkedLine(digest)}</span>
      </span>
      <span className={`text-[13px] ${digest.status === "failed" ? "text-destructive" : ""}`}>
        {statusLabel(digest)}
      </span>
    </>
  );
  const cls = "flex min-h-14 items-center justify-between gap-4 px-4 py-3";
  return digest.status === "sent" ? (
    <Link href={`/digests/${digest.id}`} className={`${cls} hover:bg-muted`}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

export function DigestDetailView({ digestId }: { digestId: string }) {
  const digest = useDigest(digestId);
  const setStatus = useSetMatchStatus();
  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-6">
      <Link
        href="/digests"
        className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center gap-1 text-[15px]"
      >
        <ArrowLeft aria-hidden="true" className="size-4" /> All digests
      </Link>
      {digest.isPending ? (
        <Skeleton aria-label="Loading digest" className="h-40 w-full" />
      ) : digest.isError ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-[15px]">
            {digest.error instanceof ApiError && digest.error.status === 404
              ? "We couldn't find this digest."
              : "We couldn't load this digest."}
          </p>
          <Button variant="outline" onClick={() => digest.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <>
          <header className="flex flex-col gap-1">
            <h1 className="text-[32px] font-semibold tracking-tight">
              {formatLocalDate(digest.data.digest_date)}
            </h1>
            <p className="text-muted-foreground text-[15px]">
              {statusLabel(digest.data)} · {checkedLine(digest.data)}
            </p>
          </header>
          {digest.data.matches.length ? (
            <ul aria-label="Matches" className="flex flex-col gap-4">
              {digest.data.matches.map((m) => (
                <li key={m.id}>
                  <MatchCard
                    match={m}
                    onStatus={(status) => setStatus.mutate({ id: m.id, status })}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-lg border p-5 text-[15px]">No jobs in this digest.</p>
          )}
        </>
      )}
    </div>
  );
}
