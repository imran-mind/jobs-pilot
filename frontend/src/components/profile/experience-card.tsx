import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Experience } from "@/lib/api/types";
import { formatMonth } from "@/lib/format";

import { SOURCE_LABEL } from "./conflict-callout";

export function sourceTag(sources: Experience["sources"]): string {
  const names = sources.map((s) => SOURCE_LABEL[s] ?? s);
  const label = names.join(" + ");
  return label === "you" ? "Added by you" : `From ${label}`;
}

export function ExperienceCard({
  experience,
  readOnly,
  onEdit,
  onDelete,
}: {
  experience: Experience;
  readOnly?: boolean;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const e = experience;
  return (
    <article
      aria-label={`${e.title} at ${e.company}`}
      className="space-y-2 rounded-lg border px-5 py-4"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="text-[15px] font-semibold">{e.title}</h3>
          <p className="text-muted-foreground text-[13px]">
            {e.company} · {formatMonth(e.start, "?")} – {formatMonth(e.end)}
          </p>
        </div>
        <span className="text-muted-foreground shrink-0 text-[12px]">{sourceTag(e.sources)}</span>
      </div>
      {e.skills.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {e.skills.map((s) => (
            <Badge key={s}>{s}</Badge>
          ))}
        </div>
      )}
      {!readOnly && (
        <div className="flex gap-2 pt-1">
          <Button type="button" variant="ghost" size="sm" onClick={onEdit}>
            Edit
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={onDelete}>
            Delete
          </Button>
        </div>
      )}
    </article>
  );
}
