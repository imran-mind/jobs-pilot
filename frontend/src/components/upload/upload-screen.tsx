"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError } from "@/lib/api/client";
import type { DocumentKind } from "@/lib/api/types";
import { stepText, useAgentRun } from "@/lib/hooks/use-agent-run";
import { useDocuments, useSaveLinkedinUrl, useUploadDocument } from "@/lib/hooks/use-documents";
import { useBuildProfile } from "@/lib/hooks/use-profile";

import { DropZone } from "./drop-zone";

function errorText(err: unknown): string {
  if (err instanceof ApiError && err.code !== "http_error") return err.message;
  return "Something went wrong. Check your connection and try again.";
}

export function UploadScreen({ onBuilt }: { onBuilt: () => void }) {
  const docs = useDocuments();
  const upload = useUploadDocument();
  const build = useBuildProfile();
  const saveUrl = useSaveLinkedinUrl();
  const [uploadingKind, setUploadingKind] = useState<DocumentKind | null>(null);
  const [uploadError, setUploadError] = useState<Partial<Record<DocumentKind, string>>>({});
  const [runId, setRunId] = useState<string | null>(null);
  const [buildError, setBuildError] = useState<string | null>(null);
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [urlState, setUrlState] = useState<{ saved?: boolean; error?: string }>({});
  const run = useAgentRun(runId);

  const resume = docs.data?.find((d) => d.kind === "resume");
  const linkedin = docs.data?.find((d) => d.kind === "linkedin_pdf");

  useEffect(() => {
    const r = run.data;
    if (!r) return;
    if (r.status === "succeeded" || r.status === "needs_input") {
      onBuilt();
    } else if (r.status === "failed") {
      setBuildError(r.error ?? "We couldn't build your profile. Try again.");
      setRunId(null);
      void docs.refetch();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- react to run status only
  }, [run.data?.status]);

  async function onFile(kind: DocumentKind, file: File) {
    setUploadingKind(kind);
    setUploadError((e) => ({ ...e, [kind]: undefined }));
    try {
      await upload.mutateAsync({ file, kind });
    } catch (err) {
      setUploadError((e) => ({ ...e, [kind]: errorText(err) }));
    } finally {
      setUploadingKind(null);
    }
  }

  async function onBuild() {
    setBuildError(null);
    try {
      if (linkedinUrl.trim() && !urlState.saved) {
        await saveUrl.mutateAsync(linkedinUrl.trim());
      }
      const { run_id } = await build.mutateAsync();
      setRunId(run_id);
    } catch (err) {
      setBuildError(errorText(err));
    }
  }

  async function onSaveUrl() {
    setUrlState({});
    try {
      await saveUrl.mutateAsync(linkedinUrl.trim());
      setUrlState({ saved: true });
    } catch (err) {
      setUrlState({ error: errorText(err) });
    }
  }

  const building = !!runId || build.isPending;

  return (
    <div className="space-y-8">
      <div className="space-y-2">
        <h1 className="text-[32px] font-semibold tracking-tight">Who are you?</h1>
        <p className="text-muted-foreground">
          Upload your resume once. We use it to find jobs that really fit, and only ever use what is
          in it.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-[17px] font-semibold">
          Resume <span className="text-muted-foreground text-[13px] font-normal">Required</span>
        </h2>
        <DropZone
          label="Resume"
          hint="PDF or DOCX, up to 5 MB"
          accept="pdf-docx"
          document={resume}
          uploading={uploadingKind === "resume"}
          error={uploadError.resume}
          onFile={(f) => onFile("resume", f)}
        />
      </section>

      <section className="space-y-3">
        <h2 className="text-[17px] font-semibold">
          LinkedIn{" "}
          <span className="text-muted-foreground text-[13px] font-normal">Recommended</span>
        </h2>
        <Tabs defaultValue="pdf" className="space-y-3">
          <TabsList>
            <TabsTrigger value="pdf">Upload PDF</TabsTrigger>
            <TabsTrigger value="url">Paste URL</TabsTrigger>
          </TabsList>
          <TabsContent value="pdf" className="space-y-2">
            <DropZone
              label="LinkedIn"
              hint="On LinkedIn: your profile → More → Save to PDF"
              accept="pdf"
              document={linkedin}
              uploading={uploadingKind === "linkedin_pdf"}
              error={uploadError.linkedin_pdf}
              onFile={(f) => onFile("linkedin_pdf", f)}
            />
          </TabsContent>
          <TabsContent value="url" className="space-y-2">
            <Label htmlFor="linkedin-url">LinkedIn profile URL</Label>
            <div className="flex gap-2">
              <Input
                id="linkedin-url"
                placeholder="https://www.linkedin.com/in/your-name"
                value={linkedinUrl}
                onChange={(e) => {
                  setLinkedinUrl(e.target.value);
                  setUrlState({});
                }}
              />
              <Button
                type="button"
                variant="outline"
                disabled={!linkedinUrl.trim() || saveUrl.isPending}
                onClick={onSaveUrl}
              >
                Save
              </Button>
            </div>
            {urlState.saved && <p className="text-muted-foreground text-[13px]">Link saved.</p>}
            {urlState.error && (
              <p role="alert" className="text-destructive text-[13px]">
                {urlState.error}
              </p>
            )}
            <p className="text-muted-foreground text-[13px]">
              We save the link for reference only. For the full picture, the PDF works best.
            </p>
          </TabsContent>
        </Tabs>
      </section>

      {buildError && (
        <p role="alert" className="text-destructive text-[15px]">
          {buildError}
        </p>
      )}

      <div className="flex items-center justify-between gap-4 border-t pt-6">
        <p aria-live="polite" className="text-muted-foreground text-[13px]">
          {building ? stepText(run.data) : ""}
        </p>
        <Button type="button" disabled={!resume || building || !!uploadingKind} onClick={onBuild}>
          {building ? "Building…" : "Build my profile"}
        </Button>
      </div>
    </div>
  );
}
