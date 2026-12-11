"use client";

import { Button } from "@/components/ui/button";
import type { Conflict } from "@/lib/api/types";

export const SOURCE_LABEL: Record<string, string> = {
  resume: "resume",
  linkedin_pdf: "LinkedIn",
  user: "you",
};

export function ConflictCallout({
  conflicts,
  busy,
  error,
  onResolve,
}: {
  conflicts: Conflict[];
  busy: boolean;
  error?: string | null;
  onResolve: (conflictId: string, value: string | null) => void;
}) {
  const open = conflicts.filter((c) => c.resolved_value == null);
  if (open.length === 0) return null;
  return (
    <section
      aria-labelledby="conflicts-heading"
      className="border-gap/40 bg-gap-muted space-y-4 rounded-lg border px-5 py-4"
    >
      <h2 id="conflicts-heading" className="text-[15px] font-semibold">
        {open.length} {open.length === 1 ? "thing" : "things"} to confirm
      </h2>
      {open.map((c) => (
        <div key={c.id} className="space-y-2">
          <p className="text-[15px]">{c.label}</p>
          <div className="flex flex-wrap gap-2">
            {c.options.map((o) => (
              <Button
                key={`${o.source}-${o.value}`}
                type="button"
                variant="outline"
                size="sm"
                disabled={busy}
                onClick={() => onResolve(c.id, o.value ?? null)}
              >
                {o.value ?? "None"} · {SOURCE_LABEL[o.source] ?? o.source}
              </Button>
            ))}
          </div>
        </div>
      ))}
      {busy && <p className="text-muted-foreground text-[13px]">Saving your answer…</p>}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
    </section>
  );
}
