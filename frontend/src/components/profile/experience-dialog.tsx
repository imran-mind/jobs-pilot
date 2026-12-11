"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Experience, ExperienceIn } from "@/lib/api/types";

const month = z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/, "Use the month picker (YYYY-MM).");

export const experienceSchema = z
  .object({
    title: z.string().trim().min(1, "Enter a job title.").max(120),
    company: z.string().trim().min(1, "Enter a company.").max(120),
    start: month,
    end: z.union([month, z.literal("")]),
    current: z.boolean(),
    location: z.string().max(120),
    skills: z.string().max(500),
    bullets: z.string().max(4000),
  })
  .superRefine((v, ctx) => {
    if (!v.current && !v.end) {
      ctx.addIssue({
        code: "custom",
        path: ["end"],
        message: "Enter an end month, or tick 'I work here now'.",
      });
    }
    if (!v.current && v.end && v.end < v.start) {
      ctx.addIssue({
        code: "custom",
        path: ["end"],
        message: "End month must be after the start month.",
      });
    }
  });

export type ExperienceForm = z.infer<typeof experienceSchema>;

function toForm(exp?: Experience): ExperienceForm {
  return {
    title: exp?.title ?? "",
    company: exp?.company ?? "",
    start: exp?.start ?? "",
    end: exp?.end ?? "",
    current: exp ? !exp.end : false,
    location: exp?.location ?? "",
    skills: exp?.skills.join(", ") ?? "",
    bullets: exp?.bullets.map((b) => b.text).join("\n") ?? "",
  };
}

export function toPayload(v: ExperienceForm): ExperienceIn {
  return {
    title: v.title.trim(),
    company: v.company.trim(),
    start: v.start,
    end: v.current ? null : v.end || null,
    location: v.location.trim() || null,
    skills: v.skills
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
    bullets: v.bullets
      .split("\n")
      .map((s) => s.replace(/^[•\-*]\s*/, "").trim())
      .filter(Boolean),
  };
}

export function ExperienceDialog({
  open,
  onOpenChange,
  experience,
  saving,
  error,
  onSave,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  experience?: Experience;
  saving: boolean;
  error?: string | null;
  onSave: (body: ExperienceIn) => void;
}) {
  const form = useForm<ExperienceForm>({
    resolver: zodResolver(experienceSchema),
    defaultValues: toForm(experience),
  });
  const { register, handleSubmit, formState, control, reset } = form;
  const current = useWatch({ control, name: "current" });

  useEffect(() => {
    if (open) reset(toForm(experience));
  }, [open, experience, reset]);

  const err = formState.errors;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={experience ? "Edit role" : "Add role"}>
        <form noValidate className="space-y-4" onSubmit={handleSubmit((v) => onSave(toPayload(v)))}>
          <Field id="exp-title" label="Job title" error={err.title?.message}>
            <Input id="exp-title" aria-invalid={!!err.title} {...register("title")} />
          </Field>
          <Field id="exp-company" label="Company" error={err.company?.message}>
            <Input id="exp-company" aria-invalid={!!err.company} {...register("company")} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field id="exp-start" label="Start" error={err.start?.message}>
              <Input
                id="exp-start"
                type="month"
                aria-invalid={!!err.start}
                {...register("start")}
              />
            </Field>
            <Field id="exp-end" label="End" error={err.end?.message}>
              <Input
                id="exp-end"
                type="month"
                disabled={current}
                aria-invalid={!!err.end}
                {...register("end")}
              />
            </Field>
          </div>
          <label className="flex items-center gap-2 text-[15px]">
            <input type="checkbox" className="size-4" {...register("current")} />I work here now
          </label>
          <Field id="exp-location" label="Location (optional)">
            <Input id="exp-location" {...register("location")} />
          </Field>
          <Field id="exp-skills" label="Stack (comma separated)">
            <Input id="exp-skills" placeholder="Python, Kafka, AWS" {...register("skills")} />
          </Field>
          <Field id="exp-bullets" label="What you did (one per line)">
            <Textarea id="exp-bullets" rows={4} {...register("bullets")} />
          </Field>
          {error && (
            <p role="alert" className="text-destructive text-[13px]">
              {error}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving…" : "Save role"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children}
      {error && <p className="text-destructive text-[13px]">{error}</p>}
    </div>
  );
}
