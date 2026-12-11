"use client";

import { Button } from "@/components/ui/button";
import { useDecideSuggestion, useSuggestions } from "@/lib/hooks/use-learning";

/** "Stop showing crypto companies?" Suggestions learned from feedback; nothing is excluded
 * until the user says yes (S66). */
export function SuggestionsBanner() {
  const suggestions = useSuggestions();
  const decide = useDecideSuggestion();
  const items = suggestions.data ?? [];
  if (items.length === 0) return null;
  return (
    <section aria-label="Suggestions from your feedback" className="flex flex-col gap-2">
      {items.map((s) => (
        <div
          key={s.id}
          className="flex flex-col gap-3 rounded-lg border p-4 sm:flex-row sm:items-center"
        >
          <p className="flex-1 text-[15px]">{s.message}</p>
          <div className="flex gap-2">
            <Button
              size="sm"
              disabled={decide.isPending}
              aria-label={`Yes, stop showing ${s.value}`}
              onClick={() => decide.mutate({ id: s.id, accept: true })}
            >
              Yes, stop showing
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={decide.isPending}
              aria-label={`No, keep showing ${s.value}`}
              onClick={() => decide.mutate({ id: s.id, accept: false })}
            >
              No
            </Button>
          </div>
        </div>
      ))}
    </section>
  );
}
