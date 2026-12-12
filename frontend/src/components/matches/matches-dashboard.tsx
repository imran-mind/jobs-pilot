"use client";

import { useState } from "react";

import { AgentSidebar, nextDigestLabel } from "@/components/matches/agent-sidebar";
import { MatchCard } from "@/components/matches/match-card";
import { SuggestionsBanner } from "@/components/learning/suggestions-banner";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { Me } from "@/lib/api/types";
import { useMe } from "@/lib/hooks/use-me";
import {
  FILTERS,
  type MatchFilter,
  useMatchStats,
  useMatches,
  useSetMatchStatus,
} from "@/lib/hooks/use-matches";
import { usePreferences } from "@/lib/hooks/use-preferences";

export function headline(count: number): string {
  return `${count} ${count === 1 ? "match" : "matches"} today`;
}

export function subline(jobsChecked: number | null | undefined): string {
  if (jobsChecked == null) return "Sorted by match.";
  return `Out of ${jobsChecked.toLocaleString("en-US")} new jobs checked overnight. Sorted by match.`;
}

export function MatchesDashboard({ onPasteJob, now }: { onPasteJob?: () => void; now?: Date }) {
  const me = useMe();
  const prefs = usePreferences();
  const stats = useMatchStats();
  const [filter, setFilter] = useState<MatchFilter>("all");
  const today = useMatches("all");
  const list = useMatches(filter);
  const setStatus = useSetMatchStatus();

  if (!me.data) return null;

  return (
    <div className="flex flex-col gap-8 lg:flex-row">
      <div className="flex min-w-0 flex-1 flex-col gap-6">
        <header className="flex flex-col gap-1">
          <h1 className="text-[32px] font-semibold tracking-tight">
            {today.data ? headline(today.data.items.length) : "Today's matches"}
          </h1>
          <p className="text-muted-foreground text-[15px]">{subline(today.data?.jobs_checked)}</p>
        </header>

        <SuggestionsBanner />

        <Tabs value={filter} onValueChange={(v) => setFilter(v as MatchFilter)}>
          <TabsList aria-label="Filter matches">
            {(Object.keys(FILTERS) as MatchFilter[]).map((key) => (
              <TabsTrigger key={key} value={key}>
                {FILTERS[key].label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>

        {list.isPending ? (
          <div aria-busy="true" aria-label="Loading matches" className="flex flex-col gap-4">
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        ) : list.isError ? (
          <div role="alert" className="flex flex-col items-start gap-3 rounded-lg border p-5">
            <p className="text-[15px]">We couldn&apos;t load your matches.</p>
            <Button variant="outline" onClick={() => list.refetch()}>
              Try again
            </Button>
          </div>
        ) : list.data.items.length === 0 ? (
          <EmptyState filter={filter} me={me.data} now={now} />
        ) : (
          <ul className="flex flex-col gap-4" aria-label="Matches">
            {list.data.items.map((m) => (
              <li key={m.id}>
                <MatchCard
                  match={m}
                  now={now}
                  onStatus={(status) => setStatus.mutate({ id: m.id, status })}
                />
              </li>
            ))}
          </ul>
        )}

        <p className="text-muted-foreground text-[15px]">
          Found a job yourself?{" "}
          <button
            type="button"
            className="text-foreground underline underline-offset-4"
            onClick={onPasteJob}
          >
            Paste its link
          </button>{" "}
          to score it and get a tailored resume.
        </p>
      </div>
      <div className="w-full lg:w-72 lg:shrink-0">
        <AgentSidebar me={me.data} prefs={prefs.data} stats={stats.data} now={now} />
      </div>
    </div>
  );
}

function EmptyState({ filter, me, now }: { filter: MatchFilter; me: Me; now?: Date }) {
  let text: string;
  if (filter === "saved")
    text = "Nothing saved yet. Save a job from its detail page to keep it here.";
  else if (filter === "applied") text = "Nothing marked as applied yet.";
  else if (me.agent.status === "paused")
    text = "Your agent is paused, so no new matches today. Resume it in Settings.";
  else if (me.agent.next_digest_at)
    text = `No matches yet today. Your next digest is ${nextDigestLabel(me, now)
      .replace(/^Today/, "today")
      .replace(/^Tomorrow/, "tomorrow")}.`;
  else text = "No matches yet today.";
  return (
    <div className="rounded-lg border p-5">
      <p className="text-[15px]">{text}</p>
    </div>
  );
}
