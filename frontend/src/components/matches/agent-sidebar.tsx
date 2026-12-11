"use client";

import Link from "next/link";

import { SkillGapsCard } from "@/components/insights/skill-gaps-card";
import { Skeleton } from "@/components/ui/skeleton";
import type { Me, MatchStats, Preferences } from "@/lib/api/types";
import { formatNextDigest } from "@/lib/format";

export function nextDigestLabel(me: Me, now?: Date): string {
  if (me.agent.status === "paused") return "Paused";
  if (!me.agent.next_digest_at) return "Not scheduled";
  return formatNextDigest(me.agent.next_digest_at, me.timezone, now);
}

export function hoursSaved(hours: number): string {
  if (hours <= 0) return "0h";
  if (hours < 1) return `~${Math.round(hours * 60)}m`;
  return `~${Math.round(hours)}h`;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 text-[15px]">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  );
}

export function AgentSidebar({
  me,
  prefs,
  stats,
  now,
}: {
  me: Me;
  prefs: Preferences | undefined;
  stats: MatchStats | undefined;
  now?: Date;
}) {
  return (
    <aside aria-label="Your agent" className="flex flex-col gap-6">
      <section className="flex flex-col gap-3 rounded-lg border p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-[15px] font-semibold">Your agent</h2>
          <Link href="/settings" className="text-[13px] underline-offset-4 hover:underline">
            Edit<span className="sr-only"> agent settings</span>
          </Link>
        </div>
        {prefs ? (
          <dl className="flex flex-col gap-2">
            <Row label="Match bar" value={`${prefs.match_threshold}%`} />
            <Row label="Per email" value={`Up to ${prefs.max_jobs_per_digest}`} />
            <Row label="Next digest" value={nextDigestLabel(me, now)} />
            <Row label="Tailored resumes" value={prefs.tailored_resumes_enabled ? "On" : "Off"} />
          </dl>
        ) : (
          <Skeleton className="h-24 w-full" />
        )}
      </section>
      <section className="flex flex-col gap-3 rounded-lg border p-5">
        <h2 className="text-[15px] font-semibold">This week</h2>
        {stats ? (
          <dl className="flex flex-col gap-2">
            <Row label="Sent" value={String(stats.sent)} />
            <Row label="Applied" value={String(stats.applied)} />
            <Row label="Time saved" value={hoursSaved(stats.est_hours_saved)} />
          </dl>
        ) : (
          <Skeleton className="h-16 w-full" />
        )}
      </section>
      <SkillGapsCard />
    </aside>
  );
}
