import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { validateFile } from "@/components/upload/drop-zone";
import { UploadScreen } from "@/components/upload/upload-screen";
import type { DocumentOut } from "@/lib/api/types";

import { resumeDoc, run } from "../mocks/fixtures";
import { server } from "../mocks/server";
import { renderWithQuery } from "../utils";

function pdf(name = "ravi_resume.pdf", size = 1000) {
  return new File([new Uint8Array(size)], name, { type: "application/pdf" });
}

function withDocs(initial: DocumentOut[]) {
  let docs = [...initial];
  server.use(
    http.get("*/api/v1/documents", () => HttpResponse.json(docs)),
    http.post("*/api/v1/documents", () => {
      docs = [{ ...resumeDoc, parse_status: "pending", parse_summary: null }];
      return HttpResponse.json(docs[0], { status: 201 });
    }),
  );
}

describe("validateFile", () => {
  it("rejects wrong types and big files", () => {
    expect(validateFile(new File(["x"], "a.png", { type: "image/png" }), "pdf-docx")).toMatch(
      /PDF or DOCX/,
    );
    expect(validateFile(new File(["x"], "a.docx"), "pdf")).toMatch(/isn't a PDF/);
    expect(validateFile(pdf("a.pdf", 6 * 1024 * 1024), "pdf")).toMatch(/over 5 MB/);
    expect(validateFile(pdf(), "pdf-docx")).toBeNull();
  });
});

describe("UploadScreen", () => {
  it("shows a validation error and does not upload", async () => {
    withDocs([]);
    const user = userEvent.setup({ applyAccept: false });
    renderWithQuery(<UploadScreen onBuilt={vi.fn()} />);
    await user.upload(
      screen.getByLabelText("Resume file"),
      new File(["x"], "photo.png", { type: "image/png" }),
    );
    expect(await screen.findByText("Upload a PDF or DOCX file.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Build my profile" })).toBeDisabled();
  });

  it("enables Build once the resume is uploaded", async () => {
    withDocs([]);
    const user = userEvent.setup();
    renderWithQuery(<UploadScreen onBuilt={vi.fn()} />);
    const build = await screen.findByRole("button", { name: "Build my profile" });
    expect(build).toBeDisabled();
    await user.upload(screen.getByLabelText("Resume file"), pdf());
    expect(await screen.findByText("ravi_resume.pdf")).toBeInTheDocument();
    await waitFor(() => expect(build).toBeEnabled());
  });

  it("shows the parse summary and Replace for an uploaded file", async () => {
    withDocs([resumeDoc]);
    renderWithQuery(<UploadScreen onBuilt={vi.fn()} />);
    expect(await screen.findByText("Parsed · 3 roles, 12 skills found")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Replace" })).toBeInTheDocument();
  });

  it("shows progress then navigates when the run needs input", async () => {
    withDocs([resumeDoc]);
    let polls = 0;
    server.use(
      http.post("*/api/v1/profile/build", () =>
        HttpResponse.json({ run_id: "run_1" }, { status: 202 }),
      ),
      http.get("*/api/v1/agent-runs/:id", () => {
        polls += 1;
        return HttpResponse.json(
          polls < 2 ? run("running", { step: "merge_sources" }) : run("needs_input"),
        );
      }),
    );
    const onBuilt = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<UploadScreen onBuilt={onBuilt} />);
    await user.click(await screen.findByRole("button", { name: "Build my profile" }));
    expect(await screen.findByText("Merging with LinkedIn…")).toBeInTheDocument();
    await waitFor(() => expect(onBuilt).toHaveBeenCalled(), { timeout: 3000 });
  });

  it("shows the error and keeps files when the run fails", async () => {
    withDocs([resumeDoc]);
    server.use(
      http.post("*/api/v1/profile/build", () =>
        HttpResponse.json({ run_id: "run_1" }, { status: 202 }),
      ),
      http.get("*/api/v1/agent-runs/:id", () =>
        HttpResponse.json(
          run("failed", {
            error: "This PDF looks like an image. Please upload a text PDF or DOCX.",
          }),
        ),
      ),
    );
    const onBuilt = vi.fn();
    const user = userEvent.setup();
    renderWithQuery(<UploadScreen onBuilt={onBuilt} />);
    await user.click(await screen.findByRole("button", { name: "Build my profile" }));
    expect(await screen.findByText(/looks like an image/)).toBeInTheDocument();
    expect(screen.getByText("ravi_resume.pdf")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Build my profile" })).toBeEnabled();
    expect(onBuilt).not.toHaveBeenCalled();
  });
});
