"use client";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { Learning } from "@/lib/api/types";
import { useLearning, useResetLearning } from "@/lib/hooks/use-learning";

export function learningStatus(l: Learning): string {
  if (l.active) return "Your agent adjusted how it scores jobs, based on your 👍 and 👎.";
  const left = Math.max(0, l.min_feedback - l.feedback_used);
  return left > 0
    ? `Rate ${left} more job${left === 1 ? "" : "s"} and your agent starts learning what you like.`
    : "Nothing to adjust yet: your ratings match how it already scores jobs.";
}

/** Settings → "What your agent learned" (S66): explainable, bounded, resettable. */
export function LearnedBlock() {
  const learning = useLearning();
  const reset = useResetLearning();
  if (!learning.data) return <Skeleton className="h-20 w-full" />;
  const l = learning.data;
  return (
    <div className="flex flex-col gap-3 rounded-lg border p-4" data-testid="learned-block">
      <p className="text-[15px]">{learningStatus(l)}</p>
      {l.active && l.explanations.length > 0 ? (
        <ul className="text-muted-foreground flex list-disc flex-col gap-1 pl-5 text-[14px]">
          {l.explanations.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      ) : null}
      {l.active ? (
        <div>
          <Button
            variant="outline"
            size="sm"
            disabled={reset.isPending}
            onClick={() => reset.mutate()}
          >
            Reset to default scoring
          </Button>
        </div>
      ) : null}
    </div>
  );
}
