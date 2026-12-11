"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/lib/api/client";
import type { DocumentKind, DocumentOut } from "@/lib/api/types";

export const documentsKey = ["documents"] as const;

export function useDocuments() {
  return useQuery({
    queryKey: documentsKey,
    queryFn: () => unwrap<DocumentOut[]>(api.GET("/api/v1/documents")),
  });
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, kind }: { file: File; kind: DocumentKind }) =>
      unwrap<DocumentOut>(
        api.POST("/api/v1/documents", {
          body: { file: file as unknown as string, kind },
          bodySerializer: () => {
            const fd = new FormData();
            fd.append("file", file);
            fd.append("kind", kind);
            return fd;
          },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: documentsKey }),
  });
}

export function useSaveLinkedinUrl() {
  return useMutation({
    mutationFn: (url: string) =>
      unwrap<{ url: string }>(api.PUT("/api/v1/profile/linkedin-url", { body: { url } })),
  });
}
