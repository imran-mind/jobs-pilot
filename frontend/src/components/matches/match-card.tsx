"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import type { MatchCard as MatchCardData, MatchStatusIn } from "@/lib/api/types";
import { jobMetaLine, relativeTime } from "@/lib/format";
import { useMatchDetail } from "@/lib/hooks/use-matches";

const DESCRIPTION_LIMIT = 1500;

export function MatchCard({
  match,
  onStatus,
  now,
}: {
  match: MatchCardData;
  onStatus: (status: MatchStatusIn) => void;
  now?: Date;
}) {
  const [open, setOpen] = useState(false);
  const detailsId = useId();
  const titleId = useId();
  const applied = match.status === "applied";
  const { job } = match;

  return (
    <Card aria-labelledby={titleId} role="article" className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-[13px] font-semibold">{match.score}% match</p>
          <h2 id={titleId} className="text-[18px] leading-snug font-semibold">
            {job.title}
          </h2>
          <p className="text-muted-foreground text-[13px]">{jobMetaLine(job)}</p>
        </div>
        {job.posted_at ? (
          <p className="text-muted-foreground shrink-0 text-[13px]">
            {relativeTime(job.posted_at, now)}
          </p>
        ) : null}
      </div>

      {match.why_fits.length || match.gaps.length ? (
        <ul className="flex flex-col gap-1 text-[15px]">
          {match.why_fits.slice(0, 3).map((line) => (
            <li key={line} className="text-fit flex gap-2">
              <span aria-hidden="true">✓</span>
              <span className="text-foreground">{line}</span>
            </li>
          ))}
          {match.gaps.slice(0, 1).map((line) => (
            <li key={line} className="text-gap flex gap-2">
              <span aria-hidden="true">–</span>
              <span className="text-foreground">
                <span className="sr-only">Gap: </span>
                {line}
              </span>
            </li>
          ))}
        </ul>
      ) : null}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <Link
          href={`/matches/${match.id}`}
          className="bg-primary text-primary-foreground inline-flex h-11 items-center rounded-md px-4 text-[15px] font-medium"
        >
          View &amp; tailored resume
        </Link>
        <label className="inline-flex min-h-11 items-center gap-2 text-[15px]">
          <Switch
            checked={applied}
            onCheckedChange={(on) => onStatus(on ? "applied" : "new")}
            aria-label={`Applied to ${job.title}`}
          />
          Applied
        </label>
        <button
          type="button"
          className="text-muted-foreground hover:text-foreground ml-auto min-h-11 text-[15px] underline-offset-4 hover:underline"
          aria-expanded={open}
          aria-controls={detailsId}
          onClick={() => setOpen((o) => !o)}
        >
          {open ? "Hide details" : "Show details"}
        </button>
      </div>

      {open ? <MatchDetails id={detailsId} matchId={match.id} company={job.company} /> : null}
    </Card>
  );
}

function MatchDetails({ id, matchId, company }: { id: string; matchId: string; company: string }) {
  const detail = useMatchDetail(matchId);
  if (detail.isPending) {
    return (
      <div id={id} aria-busy="true" aria-label="Loading details" className="flex flex-col gap-2">
        <Skeleton className="h-4 w-1/3" />
        <Skeleton className="h-20 w-full" />
      </div>
    );
  }
  if (detail.isError) {
    return (
      <div id={id} role="alert" className="text-[15px]">
        Couldn&apos;t load the details.{" "}
        <button type="button" className="underline" onClick={() => detail.refetch()}>
          Try again
        </button>
      </div>
    );
  }
  const { job, requirements } = detail.data;
  const info = job.company_info;
  const description =
    job.description_text.length > DESCRIPTION_LIMIT
      ? `${job.description_text.slice(0, DESCRIPTION_LIMIT).trimEnd()}…`
      : job.description_text;
  const facts = [
    info.size ? ["Size", info.size] : null,
    info.industry ? ["Industry", info.industry] : null,
    info.website ? ["Website", info.website] : null,
  ].filter((f): f is [string, string] => f !== null);

  return (
    <div id={id} className="flex flex-col gap-5 border-t pt-4">
      <section aria-label="Job description" className="flex flex-col gap-2">
        <h3 className="text-[15px] font-semibold">Job description</h3>
        {requirements.length ? (
          <ul className="list-disc pl-5 text-[15px]">
            {requirements.map((r) => (
              <li key={r.text}>{r.text}</li>
            ))}
          </ul>
        ) : null}
        {description ? (
          <p className="text-muted-foreground text-[15px] whitespace-pre-line">{description}</p>
        ) : null}
      </section>
      <section aria-label={`About ${company}`} className="flex flex-col gap-2">
        <h3 className="text-[15px] font-semibold">About {company}</h3>
        <p className="text-muted-foreground text-[15px]">
          {info.about ?? "No company description in the job post."}
        </p>
        {facts.length ? (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[13px]">
            {facts.map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-muted-foreground">{k}</dt>
                <dd>
                  {k === "Website" ? (
                    <a href={v} target="_blank" rel="noopener noreferrer" className="underline">
                      {v.replace(/^https?:\/\//, "")}
                    </a>
                  ) : (
                    v
                  )}
                </dd>
              </div>
            ))}
          </dl>
        ) : null}
      </section>
    </div>
  );
}
