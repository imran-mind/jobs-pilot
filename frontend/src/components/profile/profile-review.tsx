"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ErrorMessage } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api/client";
import type { Experience, Profile } from "@/lib/api/types";
import { waitForRun } from "@/lib/hooks/use-agent-run";
import {
  type ProfilePatch,
  profileKey,
  useAddExperience,
  useDeleteExperience,
  useEditExperience,
  usePatchProfile,
  useProfile,
  useResolveConflict,
  useSkillMutation,
} from "@/lib/hooks/use-profile";

import { ConflictCallout } from "./conflict-callout";
import { ExperienceCard } from "./experience-card";
import { ExperienceDialog } from "./experience-dialog";
import { SkillsSection } from "./skills-section";

export const SENIORITY_LABEL: Record<NonNullable<Profile["seniority"]>, string> = {
  intern: "Intern",
  junior: "Junior",
  mid: "Mid-level",
  senior: "Senior",
  staff: "Staff",
  principal: "Principal",
  manager: "Manager",
  director: "Director",
};

function errorText(err: unknown): string {
  if (err instanceof ApiError && err.code !== "http_error") return err.message;
  return "Something went wrong. Check your connection and try again.";
}

type DialogState = { kind: "none" } | { kind: "add" } | { kind: "edit"; exp: Experience };

export function ProfileReview({
  mode,
  onBack,
  onContinue,
  continuing,
  continueError,
}: {
  mode: "onboarding" | "page";
  onBack?: () => void;
  onContinue?: () => void;
  continuing?: boolean;
  continueError?: string | null;
}) {
  const qc = useQueryClient();
  const profile = useProfile();
  const resolve = useResolveConflict();
  const patch = usePatchProfile();
  const addExp = useAddExperience();
  const editExp = useEditExperience();
  const deleteExp = useDeleteExperience();
  const skill = useSkillMutation();

  const [waitingRun, setWaitingRun] = useState(false);
  const [resolveError, setResolveError] = useState<string | null>(null);
  const [dialog, setDialog] = useState<DialogState>({ kind: "none" });
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<Experience | null>(null);
  const [skillError, setSkillError] = useState<string | null>(null);

  if (profile.isPending) {
    return (
      <div className="space-y-4" aria-busy="true" aria-label="Loading profile">
        <Skeleton className="h-10 w-2/3" />
        <Skeleton className="h-24 w-full" />
        <Skeleton className="h-24 w-full" />
      </div>
    );
  }
  if (profile.isError) {
    if (profile.error instanceof ApiError && profile.error.status === 404) {
      return (
        <div className="space-y-4">
          <h1 className="text-[32px] font-semibold tracking-tight">No profile yet</h1>
          <p className="text-muted-foreground">Upload your resume and we&apos;ll build it.</p>
          <Button asChild>
            <Link href="/onboarding/upload">Upload resume</Link>
          </Button>
        </div>
      );
    }
    return (
      <ErrorMessage onRetry={() => void profile.refetch()}>
        We couldn&apos;t load your profile.
      </ErrorMessage>
    );
  }

  const p = profile.data;
  const isDraft = p.status === "draft";
  const resolving = resolve.isPending || waitingRun;
  const openConflicts = p.conflicts.filter((c) => c.resolved_value == null);
  const readOnly = isDraft || resolving;

  async function onResolve(conflictId: string, value: string | null) {
    setResolveError(null);
    try {
      const res = await resolve.mutateAsync({ conflict_id: conflictId, value });
      if (res.run_id) {
        setWaitingRun(true);
        const run = await waitForRun(res.run_id);
        if (run.status === "failed") setResolveError(run.error ?? "We couldn't save that.");
        await qc.invalidateQueries({ queryKey: profileKey });
      }
    } catch (err) {
      setResolveError(
        err instanceof Error && !(err instanceof ApiError) ? err.message : errorText(err),
      );
    } finally {
      setWaitingRun(false);
    }
  }

  async function onSaveExperience(body: Parameters<typeof addExp.mutateAsync>[0]) {
    setDialogError(null);
    try {
      if (dialog.kind === "edit") await editExp.mutateAsync({ id: dialog.exp.id, body });
      else await addExp.mutateAsync(body);
      setDialog({ kind: "none" });
    } catch (err) {
      setDialogError(errorText(err));
    }
  }

  function onSkill(vars: { op: "add"; name: string } | { op: "remove"; id: string }) {
    setSkillError(null);
    skill.mutate(vars, { onError: (err) => setSkillError(errorText(err)) });
  }

  return (
    <div className="space-y-10">
      <div className="space-y-2">
        <h1 className="text-[32px] font-semibold tracking-tight">
          {mode === "onboarding" ? "Here's what we understood" : "Your profile"}
        </h1>
        <p className="text-muted-foreground">
          {mode === "onboarding"
            ? "Check it once. Everything we match and write comes from this."
            : "Everything we match and write comes from this. Keep it accurate."}
        </p>
      </div>

      <ConflictCallout
        conflicts={p.conflicts}
        busy={resolving}
        error={resolveError}
        onResolve={onResolve}
      />
      {isDraft && openConflicts.length > 0 && (
        <p className="text-muted-foreground text-[13px]">
          Confirm the differences above, then you can edit the rest.
        </p>
      )}

      <SummarySection profile={p} readOnly={readOnly} onSave={(body) => patch.mutateAsync(body)} />

      <DetailsSection profile={p} readOnly={readOnly} onSave={(body) => patch.mutateAsync(body)} />

      <section aria-labelledby="experience-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 id="experience-heading" className="text-[17px] font-semibold">
            Experience
          </h2>
          {!readOnly && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setDialogError(null);
                setDialog({ kind: "add" });
              }}
            >
              Add role
            </Button>
          )}
        </div>
        {p.experiences.length === 0 ? (
          <p className="text-muted-foreground text-[15px]">No roles found. Add your roles.</p>
        ) : (
          <div className="space-y-3">
            {p.experiences.map((e) => (
              <ExperienceCard
                key={e.id}
                experience={e}
                readOnly={readOnly}
                onEdit={() => {
                  setDialogError(null);
                  setDialog({ kind: "edit", exp: e });
                }}
                onDelete={() => setToDelete(e)}
              />
            ))}
          </div>
        )}
      </section>

      <SkillsSection
        skills={p.skills}
        readOnly={readOnly}
        error={skillError}
        onAdd={(name) => onSkill({ op: "add", name })}
        onRemove={(s) => onSkill({ op: "remove", id: s.id })}
      />

      <ExperienceDialog
        open={dialog.kind !== "none"}
        onOpenChange={(o) => !o && setDialog({ kind: "none" })}
        experience={dialog.kind === "edit" ? dialog.exp : undefined}
        saving={addExp.isPending || editExp.isPending}
        error={dialogError}
        onSave={onSaveExperience}
      />

      <Dialog open={!!toDelete} onOpenChange={(o) => !o && setToDelete(null)}>
        <DialogContent
          title="Delete this role?"
          description="It won't be used for matching or resumes."
        >
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setToDelete(null)}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={deleteExp.isPending}
              onClick={async () => {
                if (!toDelete) return;
                await deleteExp.mutateAsync(toDelete.id).catch(() => undefined);
                setToDelete(null);
              }}
            >
              Delete role
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      {mode === "onboarding" && (
        <div className="space-y-3 border-t pt-6">
          {continueError && (
            <p role="alert" className="text-destructive text-[13px]">
              {continueError}
            </p>
          )}
          <div className="flex items-center justify-between">
            <Button type="button" variant="ghost" onClick={onBack}>
              Back
            </Button>
            <Button
              type="button"
              disabled={openConflicts.length > 0 || readOnly || continuing}
              onClick={onContinue}
            >
              Looks right
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function SummarySection({
  profile,
  readOnly,
  onSave,
}: {
  profile: Profile;
  readOnly: boolean;
  onSave: (body: ProfilePatch) => Promise<unknown>;
}) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(profile.summary ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  return (
    <section aria-labelledby="summary-heading" className="space-y-2">
      <div className="flex items-center justify-between">
        <h2 id="summary-heading" className="text-[17px] font-semibold">
          Summary
        </h2>
        {!readOnly && !editing && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setValue(profile.summary ?? "");
              setEditing(true);
            }}
          >
            Edit
          </Button>
        )}
      </div>
      {editing ? (
        <form
          className="space-y-2"
          onSubmit={async (e) => {
            e.preventDefault();
            setSaving(true);
            setError(null);
            try {
              await onSave({ summary: value.trim() || null });
              setEditing(false);
            } catch (err) {
              setError(errorText(err));
            } finally {
              setSaving(false);
            }
          }}
        >
          <Textarea
            aria-label="Summary"
            rows={4}
            maxLength={2000}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          {error && (
            <p role="alert" className="text-destructive text-[13px]">
              {error}
            </p>
          )}
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={saving}>
              Save
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-[15px] leading-relaxed">
          {profile.summary || <span className="text-muted-foreground">No summary yet.</span>}
        </p>
      )}
    </section>
  );
}

function DetailsSection({
  profile,
  readOnly,
  onSave,
}: {
  profile: Profile;
  readOnly: boolean;
  onSave: (body: ProfilePatch) => Promise<unknown>;
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const rows: [string, string][] = [
    ["Name", profile.contact.name ?? "—"],
    ["Level", profile.seniority ? SENIORITY_LABEL[profile.seniority] : "—"],
    ["Domain", profile.domains.length ? profile.domains.join(", ") : "—"],
    ["Based in", profile.contact.location ?? "—"],
  ];
  return (
    <section aria-labelledby="details-heading" className="space-y-2">
      <div className="flex items-center justify-between">
        <h2 id="details-heading" className="sr-only">
          Details
        </h2>
        <span />
        {!readOnly && (
          <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(true)}>
            Edit details
          </Button>
        )}
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        {rows.map(([k, v]) => (
          <div key={k}>
            <dt className="text-muted-foreground text-[13px]">{k}</dt>
            <dd className="text-[15px]">{v}</dd>
          </div>
        ))}
      </dl>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="Edit details">
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              const fd = new FormData(e.currentTarget);
              const seniority = String(fd.get("seniority") || "");
              setSaving(true);
              setError(null);
              try {
                await onSave({
                  name: String(fd.get("name") || "").trim() || null,
                  location: String(fd.get("location") || "").trim() || null,
                  seniority: (seniority || null) as Profile["seniority"],
                  domains: String(fd.get("domains") || "")
                    .split(",")
                    .map((s) => s.trim())
                    .filter(Boolean),
                });
                setOpen(false);
              } catch (err) {
                setError(errorText(err));
              } finally {
                setSaving(false);
              }
            }}
          >
            <div className="space-y-1.5">
              <Label htmlFor="d-name">Name</Label>
              <Input id="d-name" name="name" defaultValue={profile.contact.name ?? ""} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="d-level">Level</Label>
              <select
                id="d-level"
                name="seniority"
                defaultValue={profile.seniority ?? ""}
                className="border-input bg-background h-11 w-full rounded-md border px-3 text-[15px]"
              >
                <option value="">Not set</option>
                {Object.entries(SENIORITY_LABEL).map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="d-domains">Domain (comma separated)</Label>
              <Input id="d-domains" name="domains" defaultValue={profile.domains.join(", ")} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="d-location">Based in</Label>
              <Input
                id="d-location"
                name="location"
                defaultValue={profile.contact.location ?? ""}
              />
            </div>
            {error && (
              <p role="alert" className="text-destructive text-[13px]">
                {error}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saving}>
                Save
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </section>
  );
}
