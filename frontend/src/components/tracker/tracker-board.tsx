"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { MatchStatusIn, TrackerCard, TrackerColumn } from "@/lib/api/types";
import { useDismissNudge, useMoveCard, useTracker } from "@/lib/hooks/use-tracker";
import { cn } from "@/lib/utils";

const DRAG_TYPE = "application/x-jobpilot-card";

/** Application tracker (S67): drag a card to a column, or use its "Move to" menu. */
export function TrackerBoard() {
  const board = useTracker();
  const move = useMoveCard();
  const [over, setOver] = useState<string | null>(null);

  if (board.isPending) {
    return (
      <div aria-busy="true" aria-label="Loading tracker" className="flex gap-4">
        <Skeleton className="h-64 w-64" />
        <Skeleton className="h-64 w-64" />
      </div>
    );
  }
  if (board.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-3 rounded-lg border p-5">
        <p className="text-[15px]">We couldn&apos;t load your tracker.</p>
        <Button variant="outline" onClick={() => board.refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  const { columns, nudges } = board.data;

  function moveTo(cardId: string, column: TrackerColumn) {
    const current = columns.find((c) => c.items.some((i) => i.id === cardId));
    if (!current || current.id === column.id) return;
    move.mutate({ id: cardId, column: column.id, status: column.move_to as MatchStatusIn });
  }

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-[32px] font-semibold tracking-tight">Tracker</h1>
        <p className="text-muted-foreground text-[15px]">
          {nudges > 0
            ? `${nudges} application${nudges === 1 ? "" : "s"} could use a follow-up.`
            : "Drag a job to a column, or use Move to."}
        </p>
      </header>
      <div className="-mx-4 flex gap-4 overflow-x-auto px-4 pb-4">
        {columns.map((col) => (
          <section
            key={col.id}
            aria-labelledby={`col-${col.id}`}
            data-testid={`column-${col.id}`}
            onDragOver={(e) => {
              if (e.dataTransfer.types.includes(DRAG_TYPE)) {
                e.preventDefault();
                setOver(col.id);
              }
            }}
            onDragLeave={() => setOver((o) => (o === col.id ? null : o))}
            onDrop={(e) => {
              e.preventDefault();
              setOver(null);
              const id = e.dataTransfer.getData(DRAG_TYPE);
              if (id) moveTo(id, col);
            }}
            className={cn(
              "bg-muted/40 flex w-72 shrink-0 flex-col gap-3 rounded-lg border p-3",
              over === col.id && "ring-ring ring-2",
            )}
          >
            <h2 id={`col-${col.id}`} className="flex items-center gap-2 text-[15px] font-semibold">
              {col.label}
              <span className="text-muted-foreground font-normal">{col.items.length}</span>
            </h2>
            <ul className="flex min-h-16 flex-col gap-3" aria-label={col.label}>
              {col.items.map((card) => (
                <li key={card.id}>
                  <Card card={card} columns={columns} current={col.id} onMove={moveTo} />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

function Card({
  card,
  columns,
  current,
  onMove,
}: {
  card: TrackerCard;
  columns: TrackerColumn[];
  current: string;
  onMove: (id: string, column: TrackerColumn) => void;
}) {
  const dismiss = useDismissNudge();
  const selectId = `move-${card.id}`;
  return (
    <article
      draggable
      onDragStart={(e) => {
        e.dataTransfer.setData(DRAG_TYPE, card.id);
        e.dataTransfer.effectAllowed = "move";
      }}
      aria-labelledby={`title-${card.id}`}
      className="bg-background flex cursor-grab flex-col gap-2 rounded-md border p-3 active:cursor-grabbing"
    >
      <div className="flex items-start justify-between gap-2">
        <h3 id={`title-${card.id}`} className="text-[15px] leading-snug font-medium">
          <Link href={`/matches/${card.id}`} className="underline-offset-4 hover:underline">
            {card.job.title}
          </Link>
        </h3>
        <span className="text-muted-foreground shrink-0 text-[13px] tabular-nums">
          {card.score}%
        </span>
      </div>
      <p className="text-muted-foreground text-[13px]">{card.job.company}</p>
      {card.nudge ? (
        <div role="note" className="bg-muted flex flex-col gap-2 rounded-md p-2 text-[13px]">
          <p>{card.nudge}</p>
          <Button
            size="sm"
            variant="outline"
            className="self-start"
            disabled={dismiss.isPending}
            onClick={() => dismiss.mutate(card.id)}
          >
            Done<span className="sr-only">, followed up with {card.job.company}</span>
          </Button>
        </div>
      ) : null}
      <label htmlFor={selectId} className="sr-only">
        Move {card.job.title} to
      </label>
      <select
        id={selectId}
        value={current}
        onChange={(e) => {
          const col = columns.find((c) => c.id === e.target.value);
          if (col) onMove(card.id, col);
        }}
        className="border-input bg-background h-9 rounded-md border px-2 text-[13px]"
      >
        {columns.map((c) => (
          <option key={c.id} value={c.id}>
            {c.id === current ? c.label : `Move to ${c.label}`}
          </option>
        ))}
      </select>
    </article>
  );
}
