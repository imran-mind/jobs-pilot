"use client";

import { Skeleton } from "@/components/ui/skeleton";
import type { SkillGaps } from "@/lib/api/types";
import { useSkillGaps } from "@/lib/hooks/use-insights";

export function emptyNote(data: SkillGaps): string {
  if (data.jobs_considered < data.min_jobs) {
    return `Like or apply to ${data.min_jobs} jobs and we'll point out skills they keep asking for.`;
  }
  return "Nothing stands out this week. The jobs you liked ask for skills you already list.";
}

export function SkillGapsCard() {
  const gaps = useSkillGaps();
  return (
    <section
      aria-labelledby="skill-gaps-heading"
      className="flex flex-col gap-3 rounded-lg border p-5"
    >
      <h2 id="skill-gaps-heading" className="text-[15px] font-semibold">
        Skills worth a look
      </h2>
      {gaps.data ? (
        gaps.data.gaps.length ? (
          <ul aria-label="Skill gaps" className="flex flex-col gap-2">
            {gaps.data.gaps.map((g) => (
              <li key={g.canonical} className="text-[15px]">
                {g.message}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground text-[13px]">{emptyNote(gaps.data)}</p>
        )
      ) : gaps.isError ? null : (
        <Skeleton className="h-12 w-full" />
      )}
      {gaps.data?.gaps.length ? (
        <p className="text-muted-foreground text-[13px]">
          Updated weekly. Only add a skill to your profile if you really have it.
        </p>
      ) : null}
    </section>
  );
}
