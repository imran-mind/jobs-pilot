"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useAgentRun } from "@/lib/hooks/use-agent-run";
import { matchesKey } from "@/lib/hooks/use-matches";
import { useSubmitJob } from "@/lib/hooks/use-submit-job";

export const LINKEDIN_HINT =
  "We don't open LinkedIn pages. Copy the job description from LinkedIn and paste it here instead.";
const MIN_DESCRIPTION = 200;

export function isLinkedInUrl(value: string): boolean {
  try {
    const host = new URL(value.trim()).hostname.toLowerCase();
    return /(^|\.)linkedin\.(com|cn)$/.test(host) || host === "lnkd.in";
  } catch {
    return false;
  }
}

export function validateUrl(value: string): string | null {
  const v = value.trim();
  if (!v) return "Paste the job's link";
  try {
    const u = new URL(v);
    if (u.protocol !== "http:" && u.protocol !== "https:")
      return "Use a link that starts with https://";
  } catch {
    return "That doesn't look like a link";
  }
  if (isLinkedInUrl(v)) return LINKEDIN_HINT;
  return null;
}

export function validateDescription(value: string): string | null {
  const n = value.trim().length;
  if (n === 0) return "Paste the job description";
  if (n < MIN_DESCRIPTION) return "Paste the full job description, it looks too short";
  return null;
}

const STEPS: Record<string, string> = {
  analyze: "Reading the job…",
  embed: "Reading the job…",
  score: "Scoring it against your profile…",
};

type Mode = "url" | "text";

export function PasteJobDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const router = useRouter();
  const qc = useQueryClient();
  const submit = useSubmitJob();
  const [mode, setMode] = useState<Mode>("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [touched, setTouched] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const run = useAgentRun(runId);

  const linkedIn = mode === "url" && isLinkedInUrl(url);
  const error = mode === "url" ? validateUrl(url) : validateDescription(text);
  const working = submit.isPending || (!!runId && run.data?.status !== "failed");
  const serverError =
    run.data?.status === "failed"
      ? (run.data.error ?? "We couldn't score this job. Please try again.")
      : submit.error?.message;

  useEffect(() => {
    const matchId = (run.data?.output_ref as { match_id?: string } | undefined)?.match_id;
    if (run.data?.status === "succeeded" && matchId) {
      void qc.invalidateQueries({ queryKey: matchesKey });
      onOpenChange(false);
      router.push(`/matches/${matchId}`);
    }
  }, [run.data, qc, onOpenChange, router]);

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (error) return;
    setRunId(null);
    const extra = { title: title.trim() || null, company: company.trim() || null };
    submit.mutate(
      mode === "url" ? { url: url.trim(), ...extra } : { description_text: text.trim(), ...extra },
      {
        onSuccess: (r) => setRunId(r.run_id),
        onError: (err) => {
          if ("code" in err && err.code === "paste_description_required") {
            setMode("text");
            setTouched(false);
          }
        },
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !working && onOpenChange(o)}>
      <DialogContent
        title="Score a job you found"
        description="We'll score it against your profile, then you can get a tailored resume."
      >
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <Tabs value={mode} onValueChange={(v) => setMode(v as Mode)}>
            <TabsList aria-label="How to add the job">
              <TabsTrigger value="url">Paste link</TabsTrigger>
              <TabsTrigger value="text">Paste the job description</TabsTrigger>
            </TabsList>
            <TabsContent value="url" className="flex flex-col gap-2 pt-4">
              <Label htmlFor="job-url">Job link</Label>
              <Input
                id="job-url"
                type="url"
                inputMode="url"
                placeholder="https://boards.greenhouse.io/…"
                value={url}
                aria-invalid={touched && !!error}
                aria-describedby={linkedIn ? "job-url-hint" : undefined}
                onChange={(e) => setUrl(e.target.value)}
              />
              {linkedIn ? (
                <p id="job-url-hint" className="text-gap text-[13px]">
                  {LINKEDIN_HINT}{" "}
                  <button
                    type="button"
                    className="text-foreground underline underline-offset-4"
                    onClick={() => setMode("text")}
                  >
                    Paste the description
                  </button>
                </p>
              ) : null}
            </TabsContent>
            <TabsContent value="text" className="flex flex-col gap-2 pt-4">
              <Label htmlFor="job-text">Job description</Label>
              <Textarea
                id="job-text"
                rows={8}
                value={text}
                aria-invalid={touched && !!error}
                onChange={(e) => setText(e.target.value)}
              />
            </TabsContent>
          </Tabs>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="job-title">Job title (optional)</Label>
              <Input id="job-title" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="job-company">Company (optional)</Label>
              <Input
                id="job-company"
                value={company}
                onChange={(e) => setCompany(e.target.value)}
              />
            </div>
          </div>

          {touched && error && !linkedIn ? (
            <p role="alert" className="text-destructive text-[13px]">
              {error}
            </p>
          ) : null}
          {serverError && !working ? (
            <p role="alert" className="text-destructive text-[13px]">
              {serverError}
            </p>
          ) : null}
          {working ? (
            <p role="status" aria-live="polite" className="text-[15px]">
              {submit.isPending
                ? "Adding the job…"
                : (STEPS[run.data?.step ?? ""] ?? "Reading the job…")}
            </p>
          ) : null}

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              disabled={working}
              onClick={() => onOpenChange(false)}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={working}>
              {working ? "Scoring…" : "Score this job"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
