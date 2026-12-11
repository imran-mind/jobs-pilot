"use client";

import { useDeferredValue } from "react";

import { useThresholdPreview } from "@/lib/hooks/use-preferences";

/** "~3", "fewer than 1" or "0": a per-day estimate in plain words. */
export function formatPerDay(n: number): string {
  if (n <= 0) return "0";
  if (n < 1) return "fewer than 1";
  return `~${Math.round(n)}`;
}

/** The hint under the preview line, or null when the bar looks right. */
export function thresholdHint(perDay: number, max: number): string | null {
  if (perDay <= 0) return "Try a lower bar or wider filters";
  if (perDay > max) return `You'll get your top ${max}`;
  return null;
}

export function previewLine(perDay: number): string {
  const n = formatPerDay(perDay);
  const noun = perDay > 0 && perDay < 1.5 ? "job" : "jobs";
  return `Last week you'd have got ${n} ${noun} a day`;
}

export function ThresholdPreviewLine({ threshold, max }: { threshold: number; max: number }) {
  const deferred = useDeferredValue(threshold);
  const { data, isError } = useThresholdPreview(deferred);
  if (isError || !data) return null;
  const hint = thresholdHint(data.est_jobs_per_day, max);
  return (
    <p data-testid="threshold-preview" aria-live="polite" className="text-[15px]">
      {previewLine(data.est_jobs_per_day)}
      {hint && <span className="text-muted-foreground">. {hint}.</span>}
    </p>
  );
}
