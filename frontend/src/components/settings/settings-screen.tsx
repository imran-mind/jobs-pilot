"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { LearnedBlock } from "@/components/learning/learned-block";
import { validateFile } from "@/components/upload/drop-zone";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import type { DocumentKind, DocumentOut, Me, Preferences } from "@/lib/api/types";
import {
  formatClock,
  formatLocalDate,
  formatNextDigest,
  formatUsd,
  usageGraphLabel,
  usageLine,
} from "@/lib/format";
import { EXPORT_URL, useDeleteAccount } from "@/lib/hooks/use-account";
import { stepText, useAgentRun } from "@/lib/hooks/use-agent-run";
import { useDocuments, useUploadDocument } from "@/lib/hooks/use-documents";
import { useMe } from "@/lib/hooks/use-me";
import { useAgentAction, usePreferences } from "@/lib/hooks/use-preferences";
import { useBuildProfile, useProfile } from "@/lib/hooks/use-profile";
import { useUsage } from "@/lib/hooks/use-usage";

const FREQUENCY: Record<Preferences["frequency"], string> = {
  daily: "Every day",
  weekdays: "Weekdays",
  weekly: "Weekly",
};

export function statusText(me: Me, now?: Date): { title: string; detail: string } {
  const { status, paused_until, next_digest_at } = me.agent;
  if (status === "paused") {
    return {
      title: "Your agent is paused",
      detail: paused_until
        ? `No emails until ${formatLocalDate(new Intl.DateTimeFormat("en-CA", { timeZone: me.timezone }).format(new Date(paused_until)))}.`
        : "No emails until you resume it.",
    };
  }
  if (status === "active") {
    return {
      title: "Your agent is active",
      detail: next_digest_at
        ? `Next digest ${formatNextDigest(next_digest_at, me.timezone, now)
            .replace(/^Today/, "today")
            .replace(/^Tomorrow/, "tomorrow")}.`
        : "Your next digest is being scheduled.",
    };
  }
  return { title: "Your agent isn't started yet", detail: "Finish your preferences to start it." };
}

export function agentRows(
  p: Preferences,
): { id: string; label: string; value: string; href: string }[] {
  const base = "/settings/preferences";
  return [
    {
      id: "match-bar",
      label: "Match bar",
      value: `${p.match_threshold}%`,
      href: `${base}#bar-heading`,
    },
    {
      id: "per-email",
      label: "Per email",
      value: `Up to ${p.max_jobs_per_digest}`,
      href: `${base}#digest-heading`,
    },
    {
      id: "delivery",
      label: "Delivery time",
      value: formatClock(p.delivery_time),
      href: `${base}#digest-heading`,
    },
    {
      id: "frequency",
      label: "How often",
      value: FREQUENCY[p.frequency],
      href: `${base}#digest-heading`,
    },
    {
      id: "tailoring",
      label: "Tailored resumes",
      value: p.tailored_resumes_enabled ? `On, top ${p.tailor_top_k}` : "Off",
      href: `${base}#tailor-heading`,
    },
    {
      id: "filters",
      label: "Job filters",
      value: "Titles, locations, salary…",
      href: `${base}#job-heading`,
    },
  ];
}

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-[18px] font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

export function SettingsScreen({ now }: { now?: Date }) {
  const me = useMe();
  const prefs = usePreferences();
  if (!me.data) return null;
  return (
    <div className="mx-auto flex w-full max-w-[760px] flex-col gap-10">
      <h1 className="text-[32px] font-semibold tracking-tight">Settings</h1>
      <StatusCard me={me.data} now={now} />

      <Section id="agent-heading" title="Agent">
        {prefs.data ? (
          <dl className="flex flex-col divide-y rounded-lg border">
            {agentRows(prefs.data).map((r) => (
              <div key={r.id} id={r.id} className="flex scroll-mt-20 items-center gap-4 px-4 py-3">
                <dt className="text-muted-foreground w-36 shrink-0 text-[15px]">{r.label}</dt>
                <dd className="flex-1 text-[15px] font-medium">{r.value}</dd>
                <Link
                  href={r.href}
                  className="inline-flex min-h-11 items-center text-[15px] underline-offset-4 hover:underline"
                >
                  Change<span className="sr-only"> {r.label.toLowerCase()}</span>
                </Link>
              </div>
            ))}
          </dl>
        ) : (
          <Skeleton className="h-48 w-full" />
        )}
      </Section>

      <Section id="learned-heading" title="What your agent learned">
        <LearnedBlock />
      </Section>

      <Section id="documents-heading" title="Documents">
        <DocumentsBlock />
      </Section>

      <Section id="plan-heading" title="Plan">
        <div className="rounded-lg border p-5">
          <p className="text-[15px] font-medium">Early access</p>
          <p className="text-muted-foreground text-[15px]">
            Everything included while we test. Paid plans come later.
          </p>
          <UsageLine />
        </div>
      </Section>

      <Section id="privacy-heading" title="Privacy & data">
        <PrivacyBlock />
      </Section>
    </div>
  );
}

function StatusCard({ me, now }: { me: Me; now?: Date }) {
  const action = useAgentAction();
  const { title, detail } = statusText(me, now);
  const paused = me.agent.status === "paused";
  return (
    <section
      aria-label="Agent status"
      className="flex flex-col gap-4 rounded-lg border p-5 sm:flex-row sm:items-center sm:justify-between"
    >
      <div>
        <p className="text-[18px] font-semibold">{title}</p>
        <p className="text-muted-foreground text-[15px]">{detail}</p>
      </div>
      {me.agent.status === "draft" ? null : paused ? (
        <Button disabled={action.isPending} onClick={() => action.mutate({ kind: "resume" })}>
          Resume
        </Button>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={action.isPending}
            onClick={() => action.mutate({ kind: "pause", days: 7 })}
          >
            Pause for a week
          </Button>
          <Button
            variant="outline"
            disabled={action.isPending}
            onClick={() => action.mutate({ kind: "pause" })}
          >
            Pause until I resume
          </Button>
        </div>
      )}
      {action.isError ? (
        <p role="alert" className="text-destructive text-[13px]">
          {action.error.message}
        </p>
      ) : null}
    </section>
  );
}

const DOC_LABELS: Record<DocumentKind, string> = { resume: "Resume", linkedin_pdf: "LinkedIn PDF" };

function DocumentsBlock() {
  const docs = useDocuments();
  const profile = useProfile();
  const router = useRouter();
  const build = useBuildProfile();
  const [runId, setRunId] = useState<string | null>(null);
  const run = useAgentRun(runId);
  const [replaced, setReplaced] = useState(false);

  useEffect(() => {
    const s = run.data?.status;
    if (s === "succeeded" || s === "needs_input") router.push("/profile");
  }, [run.data?.status, router]);

  const byKind = (k: DocumentKind) => docs.data?.find((d) => d.kind === k);
  const building = build.isPending || (!!runId && run.data?.status !== "failed");
  const p = profile.data;

  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col divide-y rounded-lg border" aria-label="Documents">
        {(["resume", "linkedin_pdf"] as const).map((kind) => (
          <li key={kind}>
            <DocumentRow kind={kind} doc={byKind(kind)} onReplaced={() => setReplaced(true)} />
          </li>
        ))}
        <li className="flex items-center gap-4 px-4 py-3">
          <span className="flex-1">
            <span className="block text-[15px] font-medium">Profile summary</span>
            <span className="text-muted-foreground text-[13px]">
              {p ? `${p.experiences.length} roles, ${p.skills.length} skills` : "Not built yet"}
            </span>
          </span>
          <Link
            href="/profile"
            className="inline-flex min-h-11 items-center text-[15px] underline-offset-4 hover:underline"
          >
            Review
          </Link>
        </li>
      </ul>
      {replaced ? (
        <div role="status" className="flex flex-col items-start gap-2 rounded-lg border p-4">
          <p className="text-[15px]">
            Document updated. Rebuild your profile so matching and tailored resumes use it.
          </p>
          <Button
            disabled={building}
            onClick={async () => setRunId((await build.mutateAsync()).run_id)}
          >
            {building ? stepText(run.data, "Rebuilding…") : "Rebuild my profile"}
          </Button>
          {run.data?.status === "failed" ? (
            <p role="alert" className="text-destructive text-[13px]">
              {run.data.error ?? "We couldn't rebuild your profile. Try again."}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export function DocumentRow({
  kind,
  doc,
  onReplaced,
}: {
  kind: DocumentKind;
  doc: DocumentOut | undefined;
  onReplaced: () => void;
}) {
  const upload = useUploadDocument();
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const label = DOC_LABELS[kind];

  async function onFile(file: File | undefined) {
    if (!file) return;
    const problem = validateFile(file, kind === "resume" ? "pdf-docx" : "pdf");
    setError(problem);
    if (problem) return;
    try {
      await upload.mutateAsync({ file, kind });
      onReplaced();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed. Try again.");
    }
  }

  return (
    <div className="flex flex-col gap-1 px-4 py-3">
      <div className="flex items-center gap-4">
        <span className="flex-1">
          <span className="block text-[15px] font-medium">{label}</span>
          <span className="text-muted-foreground text-[13px]">
            {doc
              ? [
                  doc.filename,
                  doc.updated_at && `updated ${formatLocalDate(doc.updated_at.slice(0, 10))}`,
                ]
                  .filter(Boolean)
                  .join(" · ")
              : "Not uploaded"}
          </span>
        </span>
        <input
          ref={input}
          type="file"
          className="sr-only"
          aria-label={`Choose a new ${label}`}
          accept={kind === "resume" ? ".pdf,.docx" : ".pdf"}
          onChange={(e) => {
            void onFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <Button
          variant="outline"
          size="sm"
          disabled={upload.isPending}
          onClick={() => input.current?.click()}
        >
          {upload.isPending ? "Uploading…" : doc ? "Replace" : "Upload"}
          <span className="sr-only"> {label}</span>
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-destructive text-[13px]">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function UsageLine() {
  const usage = useUsage();
  if (!usage.data) return null;
  const { cost_usd, by_graph } = usage.data;
  return (
    <div className="mt-3 flex items-center gap-3 border-t pt-3">
      <p className="flex-1 text-[15px]" data-testid="usage-line">
        {usageLine(cost_usd)}
      </p>
      {by_graph.length > 0 ? (
        <Popover>
          <PopoverTrigger className="inline-flex min-h-11 items-center text-[15px] underline-offset-4 hover:underline">
            Breakdown
          </PopoverTrigger>
          <PopoverContent aria-label="AI usage this month">
            <dl className="flex flex-col gap-2 text-[14px]">
              {by_graph.map((g) => (
                <div key={g.graph} className="flex justify-between gap-4">
                  <dt className="text-muted-foreground">{usageGraphLabel(g.graph)}</dt>
                  <dd className="font-medium tabular-nums">{formatUsd(g.cost_usd)}</dd>
                </div>
              ))}
            </dl>
          </PopoverContent>
        </Popover>
      ) : null}
    </div>
  );
}

function PrivacyBlock() {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col divide-y rounded-lg border">
      <div className="flex items-center gap-4 px-4 py-3">
        <span className="flex-1">
          <span className="block text-[15px] font-medium">Export my data</span>
          <span className="text-muted-foreground text-[13px]">
            Everything we hold about you, as JSON.
          </span>
        </span>
        <Button variant="outline" size="sm" asChild>
          <a href={EXPORT_URL} download>
            Export (JSON)
          </a>
        </Button>
      </div>
      <div className="flex items-center gap-4 px-4 py-3">
        <span className="flex-1">
          <span className="block text-[15px] font-medium">Delete account and all data</span>
          <span className="text-muted-foreground text-[13px]">
            Removes your documents, profile, matches, resumes, feedback and history. This can&apos;t
            be undone.
          </span>
        </span>
        <Button
          variant="outline"
          size="sm"
          className="text-destructive"
          onClick={() => setOpen(true)}
        >
          Delete account
        </Button>
      </div>
      <DeleteAccountDialog open={open} onOpenChange={setOpen} />
    </div>
  );
}

export function DeleteAccountDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const del = useDeleteAccount();
  const [typed, setTyped] = useState("");
  const confirmed = typed.trim() === "DELETE";
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!del.isPending) {
          setTyped("");
          onOpenChange(o);
        }
      }}
    >
      <DialogContent
        title="Delete your account?"
        description="This deletes your documents, profile, matches, tailored resumes, feedback and digest history, and stops your emails. It can't be undone."
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (confirmed) del.mutate();
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="confirm-delete">Type DELETE to confirm</Label>
            <Input
              id="confirm-delete"
              autoComplete="off"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
            />
          </div>
          {del.isError ? (
            <p role="alert" className="text-destructive text-[13px]">
              We couldn&apos;t delete your account. Try again.
            </p>
          ) : null}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={del.isPending}
            >
              Cancel
            </Button>
            <Button type="submit" variant="destructive" disabled={!confirmed || del.isPending}>
              {del.isPending ? "Deleting…" : "Delete everything"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
