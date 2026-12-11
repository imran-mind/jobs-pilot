"use client";

import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { DocumentOut } from "@/lib/api/types";
import { MAX_UPLOAD_BYTES } from "@/lib/constants";
import { cn } from "@/lib/utils";

export const PDF_MIME = "application/pdf";
export const DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

export type AcceptKind = "pdf" | "pdf-docx";

/** Client-side check before upload. The server re-checks with content sniffing. */
export function validateFile(file: File, accept: AcceptKind): string | null {
  const name = file.name.toLowerCase();
  const isPdf = file.type === PDF_MIME || name.endsWith(".pdf");
  const isDocx = file.type === DOCX_MIME || name.endsWith(".docx");
  if (accept === "pdf" && !isPdf) return "That file isn't a PDF. Upload the PDF from LinkedIn.";
  if (accept === "pdf-docx" && !isPdf && !isDocx) return "Upload a PDF or DOCX file.";
  if (file.size > MAX_UPLOAD_BYTES) return "That file is over 5 MB. Upload a smaller file.";
  if (file.size === 0) return "That file is empty.";
  return null;
}

export function parseSummaryText(doc: DocumentOut): string | null {
  if (doc.parse_status === "failed") return doc.parse_error ?? "We couldn't read this file.";
  if (doc.parse_status === "parsed" && doc.parse_summary) {
    const { roles, skills } = doc.parse_summary;
    return `Parsed · ${roles} ${roles === 1 ? "role" : "roles"}, ${skills} ${skills === 1 ? "skill" : "skills"} found`;
  }
  return null;
}

export function DropZone({
  label,
  hint,
  accept,
  document,
  uploading,
  error,
  onFile,
}: {
  label: string;
  hint: string;
  accept: AcceptKind;
  document?: DocumentOut;
  uploading?: boolean;
  error?: string | null;
  onFile: (file: File) => void;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const shownError = localError ?? error ?? null;

  function pick(file: File | undefined) {
    if (!file) return;
    const problem = validateFile(file, accept);
    setLocalError(problem);
    if (!problem) onFile(file);
  }

  const summary = document ? parseSummaryText(document) : null;

  return (
    <div className="space-y-2">
      <div
        data-testid={`drop-${label.toLowerCase().replace(/\W+/g, "-")}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files[0]);
        }}
        className={cn(
          "rounded-lg border border-dashed px-5 py-6 transition-colors",
          dragging && "border-foreground bg-muted",
          shownError && "border-destructive/50",
        )}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          className="sr-only"
          aria-label={`${label} file`}
          accept={accept === "pdf" ? ".pdf,application/pdf" : `.pdf,.docx,${PDF_MIME},${DOCX_MIME}`}
          onChange={(e) => {
            pick(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        {document ? (
          <div className="flex items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="truncate text-[15px] font-medium">{document.filename}</p>
              <p
                className={cn(
                  "text-[13px]",
                  document.parse_status === "failed" ? "text-destructive" : "text-muted-foreground",
                )}
              >
                {uploading ? "Uploading…" : (summary ?? "Uploaded")}
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={uploading}
              onClick={() => inputRef.current?.click()}
            >
              Replace
            </Button>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-2 text-center">
            <p className="text-[15px]">
              {uploading ? "Uploading…" : "Drag a file here, or"}{" "}
              {!uploading && (
                <button
                  type="button"
                  className="font-medium underline underline-offset-4"
                  onClick={() => inputRef.current?.click()}
                >
                  browse
                </button>
              )}
            </p>
            <p className="text-muted-foreground text-[13px]">{hint}</p>
          </div>
        )}
      </div>
      {shownError && (
        <p role="alert" className="text-destructive text-[13px]">
          {shownError}
        </p>
      )}
    </div>
  );
}
