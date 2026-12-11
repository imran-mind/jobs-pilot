"use client";

import { X } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** A list of short strings edited as chips, with optional suggestions (native datalist). */
export function ChipsInput({
  label,
  values,
  onChange,
  suggestions = [],
  placeholder,
  max = 10,
}: {
  label: string;
  values: string[];
  onChange: (values: string[]) => void;
  suggestions?: readonly string[];
  placeholder?: string;
  max?: number;
}) {
  const id = useId();
  const [draft, setDraft] = useState("");

  function add() {
    const v = draft.trim();
    if (!v) return;
    if (!values.some((x) => x.toLowerCase() === v.toLowerCase()) && values.length < max) {
      onChange([...values, v]);
    }
    setDraft("");
  }

  return (
    <div className="space-y-2">
      {values.length > 0 && (
        <ul aria-label={label} className="flex flex-wrap gap-2">
          {values.map((v) => (
            <li
              key={v}
              className="inline-flex items-center gap-1 rounded-full border py-1 pr-1 pl-3 text-[13px]"
            >
              {v}
              <button
                type="button"
                aria-label={`Remove ${v}`}
                className="hover:bg-accent flex size-6 items-center justify-center rounded-full"
                onClick={() => onChange(values.filter((x) => x !== v))}
              >
                <X className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex max-w-md gap-2">
        <Input
          aria-label={`Add ${label.toLowerCase()}`}
          list={suggestions.length ? `${id}-list` : undefined}
          placeholder={placeholder}
          value={draft}
          maxLength={80}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        />
        <Button
          type="button"
          variant="outline"
          disabled={!draft.trim() || values.length >= max}
          onClick={add}
        >
          Add
        </Button>
      </div>
      {suggestions.length > 0 && (
        <datalist id={`${id}-list`}>
          {suggestions.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
      )}
    </div>
  );
}
