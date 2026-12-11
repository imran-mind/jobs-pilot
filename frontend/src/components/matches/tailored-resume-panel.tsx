"use client";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { TailoredResume } from "@/lib/api/types";
import { formatMonth } from "@/lib/format";
import {
  resumeFileUrl,
  useGenerateTailoredResume,
  useTailoredResume,
} from "@/lib/hooks/use-tailored-resume";

export const FALLBACK_NOTE =
  "We couldn't tailor this one without stretching the truth, so here's your original resume, reordered.";
export const GROUNDED_NOTE = "Every line traces back to your profile. Nothing invented.";

export type PanelState = "loading" | "none" | "generating" | "ready" | "fallback" | "failed";

export function panelState(
  resume: TailoredResume | null | undefined,
  starting = false,
): PanelState {
  if (starting) return "generating";
  if (resume === undefined) return "loading";
  if (resume === null) return "none";
  if (resume.status === "pending") return "generating";
  return resume.status;
}

export function TailoredResumePanel({ matchId }: { matchId: string }) {
  const resume = useTailoredResume(matchId);
  const generate = useGenerateTailoredResume(matchId);
  const state = resume.isError ? "failed" : panelState(resume.data, generate.isPending);

  return (
    <section
      aria-labelledby="tailored-heading"
      className="flex flex-col gap-4 rounded-lg border p-5"
    >
      <h2 id="tailored-heading" className="text-[18px] font-semibold">
        Tailored resume
      </h2>

      {state === "loading" ? <Skeleton className="h-24 w-full" /> : null}

      {state === "none" ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-muted-foreground text-[15px]">
            Reorders and rewrites your real experience to fit this role. Never adds anything you
            haven&apos;t done.
          </p>
          <Button onClick={() => generate.mutate()}>Generate tailored resume</Button>
        </div>
      ) : null}

      {state === "generating" ? (
        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          <p className="text-[15px]">Tailoring your resume to this job…</p>
          <Skeleton className="h-24 w-full" />
        </div>
      ) : null}

      {state === "failed" ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-[15px]">Something went wrong while tailoring. Please try again.</p>
          <Button variant="outline" onClick={() => generate.mutate()}>
            Try again
          </Button>
        </div>
      ) : null}

      {(state === "ready" || state === "fallback") && resume.data ? (
        <ResumeView matchId={matchId} resume={resume.data} fallback={state === "fallback"} />
      ) : null}
      {generate.isError && state !== "failed" ? (
        <p role="alert" className="text-destructive text-[13px]">
          {generate.error.message}
        </p>
      ) : null}
    </section>
  );
}

function ResumeView({
  matchId,
  resume,
  fallback,
}: {
  matchId: string;
  resume: TailoredResume;
  fallback: boolean;
}) {
  const changes = resume.changes ?? [];
  return (
    <div className="flex flex-col gap-4">
      {fallback ? (
        <p className="bg-gap-muted rounded-md px-4 py-3 text-[15px]">{FALLBACK_NOTE}</p>
      ) : null}
      <Tabs defaultValue="preview">
        <TabsList aria-label="Tailored resume views">
          <TabsTrigger value="preview">Preview</TabsTrigger>
          <TabsTrigger value="changes">What changed · {changes.length}</TabsTrigger>
        </TabsList>
        <TabsContent value="preview" className="pt-4">
          {resume.content ? <ResumePreview content={resume.content} /> : null}
        </TabsContent>
        <TabsContent value="changes" className="pt-4">
          {changes.length ? (
            <ul aria-label="What changed" className="flex flex-col gap-3">
              {changes.map((c, i) => (
                <li key={`${c.what}-${i}`} className="text-[15px]">
                  <p>{c.what}</p>
                  <p className="text-muted-foreground text-[13px]">Source: {c.source}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground text-[15px]">No wording changes, only order.</p>
          )}
        </TabsContent>
      </Tabs>
      <div className="flex flex-wrap gap-2">
        {(resume.formats ?? []).map((f) => (
          <Button key={f} variant="outline" asChild>
            <a href={resumeFileUrl(matchId, f)} download>
              Download {f.toUpperCase()}
            </a>
          </Button>
        ))}
      </div>
      <p className="text-muted-foreground text-[13px]">{GROUNDED_NOTE}</p>
    </div>
  );
}

type Content = NonNullable<TailoredResume["content"]>;

function ResumePreview({ content }: { content: Content }) {
  return (
    <article aria-label="Resume preview" className="flex flex-col gap-4 text-[15px]">
      {content.headline ? <p className="font-semibold">{content.headline}</p> : null}
      {content.summary?.length ? <p>{content.summary.map((l) => l.text).join(" ")}</p> : null}
      {content.experiences?.map((e) => (
        <div key={e.experience_id} className="flex flex-col gap-1">
          <p className="font-semibold">
            {e.title} · {e.company}
          </p>
          <p className="text-muted-foreground text-[13px]">
            {formatMonth(e.start, "")} – {formatMonth(e.end)}
          </p>
          <ul className="list-disc pl-5">
            {e.bullets?.map((b) => (
              <li key={b.text}>{b.text}</li>
            ))}
          </ul>
        </div>
      ))}
      {content.skills?.length ? (
        <p>
          <span className="font-semibold">Skills: </span>
          {content.skills.join(", ")}
        </p>
      ) : null}
    </article>
  );
}
