"use client";

import { X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { Skill } from "@/lib/api/types";
import { formatYears } from "@/lib/format";

export function skillEvidence(skill: Skill): string {
  if (skill.user_added && skill.years_used <= 0) return "Added by you";
  const parts = [formatYears(skill.years_used)];
  if (skill.last_used) parts.push(`last used ${skill.last_used.slice(0, 4)}`);
  return parts.join(" · ");
}

export function SkillsSection({
  skills,
  readOnly,
  error,
  onAdd,
  onRemove,
}: {
  skills: Skill[];
  readOnly?: boolean;
  error?: string | null;
  onAdd: (name: string) => void;
  onRemove: (skill: Skill) => void;
}) {
  const [name, setName] = useState("");
  return (
    <section aria-labelledby="skills-heading" className="space-y-3">
      <h2 id="skills-heading" className="text-[17px] font-semibold">
        Skills, with evidence
      </h2>
      {skills.length === 0 ? (
        <p className="text-muted-foreground text-[15px]">No skills yet. Add the ones you use.</p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {skills.map((s) => (
            <li
              key={s.id}
              className="inline-flex items-center gap-2 rounded-full border py-1 pr-1 pl-3 text-[13px]"
            >
              <span className="font-medium">{s.name}</span>
              <span className="text-muted-foreground">{skillEvidence(s)}</span>
              {!readOnly && (
                <button
                  type="button"
                  aria-label={`Remove ${s.name}`}
                  className="hover:bg-accent flex size-6 items-center justify-center rounded-full"
                  onClick={() => onRemove(s)}
                >
                  <X className="size-3.5" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {!readOnly && (
        <form
          className="flex max-w-sm gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const v = name.trim();
            if (!v) return;
            onAdd(v);
            setName("");
          }}
        >
          <Input
            aria-label="New skill"
            placeholder="Add a skill"
            value={name}
            maxLength={60}
            onChange={(e) => setName(e.target.value)}
          />
          <Button type="submit" variant="outline" disabled={!name.trim()}>
            Add skill
          </Button>
        </form>
      )}
      {error && (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      )}
      <p className="text-muted-foreground text-[13px]">
        Tailored resumes only use skills listed here.
      </p>
    </section>
  );
}
