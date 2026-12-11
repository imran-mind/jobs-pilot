"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import type { PreferenceLocation, Preferences, PreferencesIn } from "@/lib/api/types";
import { MAX_JOBS_OPTIONS, THRESHOLD_PRESETS } from "@/lib/constants";
import { cn } from "@/lib/utils";

import { ChipsInput } from "./chips-input";
import { ThresholdPreviewLine } from "./threshold-preview";

export const LOCATION_SUGGESTIONS = [
  "Remote · global",
  "Remote · India",
  "Remote · EU",
  "Remote · US",
  "Bangalore",
  "Hyderabad",
  "Pune",
  "Mumbai",
  "Delhi",
  "Gurugram",
  "Chennai",
  "London",
  "Berlin",
  "Amsterdam",
  "Dublin",
  "New York",
  "San Francisco",
  "Seattle",
  "Toronto",
  "Singapore",
  "Dubai",
] as const;

export const WORK_MODES = [
  { value: "remote", label: "Remote" },
  { value: "hybrid", label: "Hybrid" },
  { value: "onsite", label: "On-site" },
] as const;

export const CURRENCIES = ["INR", "USD", "EUR", "GBP"] as const;
export const COMPANY_SIZES = ["1-50", "51-200", "201-1000", "1001-5000", "5000+"] as const;
export const AUTH_COUNTRIES = ["IN", "US", "GB", "DE", "NL", "IE", "CA", "SG", "AE", "AU"] as const;
export const AUTH_STATUS = [
  { value: "citizen", label: "Citizen" },
  { value: "permit", label: "Have a work permit" },
  { value: "needs_sponsorship", label: "Need sponsorship" },
] as const;

const digits = z.string().regex(/^\d*$/, "Numbers only.");

export const preferencesSchema = z.object({
  target_titles: z.array(z.string()).max(10),
  locations: z.array(z.string()).max(15),
  work_modes: z
    .array(z.enum(["remote", "hybrid", "onsite"]))
    .min(1, "Pick at least one work mode."),
  salary_amount: digits.max(12, "That number is too long."),
  salary_currency: z.enum(CURRENCIES),
  company_sizes: z.array(z.enum(COMPANY_SIZES)),
  excluded_industries: z.array(z.string()).max(30),
  work_authorization: z
    .array(
      z.object({
        country_code: z.string(),
        status: z.enum(["citizen", "permit", "needs_sponsorship"]),
      }),
    )
    .max(10),
  notice_period_days: digits.refine((v) => v === "" || Number(v) <= 365, "Up to 365 days."),
  match_threshold: z.number().int().min(0).max(100),
  max_jobs_per_digest: z.union([z.literal(5), z.literal(10), z.literal(20)]),
  delivery_time: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, "Pick a time."),
  frequency: z.enum(["daily", "weekdays", "weekly"]),
  tailored_resumes_enabled: z.boolean(),
  outreach_drafts_enabled: z.boolean(),
  instant_alerts_enabled: z.boolean(),
  timezone: z.string().min(1),
});

export type PreferencesFormValues = z.infer<typeof preferencesSchema>;

export function toFormValues(p: Preferences, timezone: string): PreferencesFormValues {
  return {
    target_titles: p.target_titles ?? [],
    locations: (p.locations ?? []).map((l) => l.label),
    work_modes: p.work_modes ?? ["remote", "hybrid", "onsite"],
    salary_amount: p.salary_floor ? String(p.salary_floor.amount) : "",
    salary_currency: (CURRENCIES as readonly string[]).includes(p.salary_floor?.currency ?? "")
      ? (p.salary_floor!.currency as (typeof CURRENCIES)[number])
      : "INR",
    company_sizes: p.company_sizes ?? [],
    excluded_industries: p.excluded_industries ?? [],
    work_authorization: p.work_authorization ?? [],
    notice_period_days: p.notice_period_days == null ? "" : String(p.notice_period_days),
    match_threshold: p.match_threshold,
    max_jobs_per_digest: p.max_jobs_per_digest,
    delivery_time: p.delivery_time,
    frequency: p.frequency,
    tailored_resumes_enabled: p.tailored_resumes_enabled,
    outreach_drafts_enabled: p.outreach_drafts_enabled,
    instant_alerts_enabled: p.instant_alerts_enabled,
    timezone,
  };
}

/** Form values → API body. Keeps already-normalised locations; new labels are normalised server-side. */
export function toPayload(v: PreferencesFormValues, initial: Preferences): PreferencesIn {
  const known = new Map((initial.locations ?? []).map((l) => [l.label, l]));
  const locations: PreferenceLocation[] = v.locations.map(
    (label) => known.get(label) ?? { label, kind: "city" },
  );
  return {
    target_titles: v.target_titles,
    locations,
    work_modes: v.work_modes,
    salary_floor: v.salary_amount
      ? { amount: Number(v.salary_amount), currency: v.salary_currency, period: "year" }
      : null,
    company_sizes: v.company_sizes,
    excluded_industries: v.excluded_industries,
    excluded_companies: initial.excluded_companies ?? [],
    work_authorization: v.work_authorization,
    notice_period_days: v.notice_period_days === "" ? null : Number(v.notice_period_days),
    match_threshold: v.match_threshold,
    max_jobs_per_digest: v.max_jobs_per_digest,
    delivery_time: v.delivery_time,
    frequency: v.frequency,
    tailored_resumes_enabled: v.tailored_resumes_enabled,
    outreach_drafts_enabled: v.outreach_drafts_enabled,
    instant_alerts_enabled: v.instant_alerts_enabled,
    alert_threshold: initial.alert_threshold,
    tailor_top_k: initial.tailor_top_k,
  };
}

function timezones(current: string): string[] {
  let all: string[] = [];
  try {
    all = Intl.supportedValuesOf("timeZone");
  } catch {
    all = [];
  }
  return all.includes(current) ? all : [current, ...all];
}

function Toggle({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        "h-9 rounded-md border px-3 text-[13px] font-medium transition-colors",
        pressed ? "border-foreground bg-foreground text-background" : "hover:bg-accent",
      )}
    >
      {children}
    </button>
  );
}

function toggleIn<T>(list: T[], v: T): T[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

export function PreferencesForm({
  initial,
  timezone,
  submitLabel,
  submitting,
  error,
  onBack,
  onSubmit,
}: {
  initial: Preferences;
  timezone: string;
  submitLabel: string;
  submitting: boolean;
  error?: string | null;
  onBack?: () => void;
  onSubmit: (body: PreferencesIn, timezone: string) => void;
}) {
  const form = useForm<PreferencesFormValues>({
    resolver: zodResolver(preferencesSchema),
    defaultValues: toFormValues(initial, timezone),
  });
  const { control, register, handleSubmit, setValue, formState } = form;
  const [moreOpen, setMoreOpen] = useState(false);
  const [authCountry, setAuthCountry] = useState<string>("IN");
  const [authStatus, setAuthStatus] = useState<string>("citizen");
  const threshold = useWatch({ control, name: "match_threshold" });
  const maxJobs = useWatch({ control, name: "max_jobs_per_digest" });
  const errors = formState.errors;

  return (
    <form
      noValidate
      className="space-y-10"
      onSubmit={handleSubmit((v) => onSubmit(toPayload(v, initial), v.timezone))}
    >
      <p className="text-muted-foreground">
        Filters are strict: a job outside them is never sent, however good the skills match.
      </p>

      <section aria-labelledby="job-heading" className="space-y-5">
        <h2 id="job-heading" className="text-[17px] font-semibold">
          The job
        </h2>
        <div className="space-y-2">
          <p className="text-[15px] font-medium">Target titles</p>
          <Controller
            control={control}
            name="target_titles"
            render={({ field }) => (
              <ChipsInput
                label="Target titles"
                values={field.value}
                onChange={field.onChange}
                placeholder="e.g. Senior Backend Engineer"
              />
            )}
          />
        </div>
        <div className="space-y-2">
          <p className="text-[15px] font-medium">Locations</p>
          <Controller
            control={control}
            name="locations"
            render={({ field }) => (
              <ChipsInput
                label="Locations"
                values={field.value}
                onChange={field.onChange}
                suggestions={LOCATION_SUGGESTIONS}
                placeholder="City, or Remote · global"
                max={15}
              />
            )}
          />
        </div>
        <div className="space-y-2">
          <p id="work-mode-label" className="text-[15px] font-medium">
            Work mode
          </p>
          <Controller
            control={control}
            name="work_modes"
            render={({ field }) => (
              <div role="group" aria-labelledby="work-mode-label" className="flex gap-2">
                {WORK_MODES.map((m) => (
                  <Toggle
                    key={m.value}
                    pressed={field.value.includes(m.value)}
                    onClick={() => field.onChange(toggleIn(field.value, m.value))}
                  >
                    {m.label}
                  </Toggle>
                ))}
              </div>
            )}
          />
          {errors.work_modes && (
            <p className="text-destructive text-[13px]">{errors.work_modes.message}</p>
          )}
        </div>
        <div className="space-y-2">
          <Label htmlFor="salary">Minimum salary (per year)</Label>
          <div className="flex max-w-sm gap-2">
            <Input
              id="salary"
              inputMode="numeric"
              placeholder="Any"
              aria-invalid={!!errors.salary_amount}
              {...register("salary_amount")}
            />
            <select
              aria-label="Currency"
              className="border-input bg-background h-11 rounded-md border px-3 text-[15px]"
              {...register("salary_currency")}
            >
              {CURRENCIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          {errors.salary_amount && (
            <p className="text-destructive text-[13px]">{errors.salary_amount.message}</p>
          )}
        </div>

        <div className="rounded-lg border">
          <button
            type="button"
            aria-expanded={moreOpen}
            aria-controls="more-filters"
            onClick={() => setMoreOpen((o) => !o)}
            className="flex w-full items-center justify-between px-4 py-3 text-left text-[15px]"
          >
            <span>More filters: company size, industries to avoid, visa, notice period</span>
            <ChevronDown className={cn("size-4 transition-transform", moreOpen && "rotate-180")} />
          </button>
          {moreOpen && (
            <div id="more-filters" className="space-y-5 border-t px-4 py-4">
              <div className="space-y-2">
                <p id="size-label" className="text-[15px] font-medium">
                  Company size
                </p>
                <Controller
                  control={control}
                  name="company_sizes"
                  render={({ field }) => (
                    <div role="group" aria-labelledby="size-label" className="flex flex-wrap gap-2">
                      {COMPANY_SIZES.map((s) => (
                        <Toggle
                          key={s}
                          pressed={field.value.includes(s)}
                          onClick={() => field.onChange(toggleIn(field.value, s))}
                        >
                          {s}
                        </Toggle>
                      ))}
                    </div>
                  )}
                />
                <p className="text-muted-foreground text-[13px]">None selected means any size.</p>
              </div>
              <div className="space-y-2">
                <p className="text-[15px] font-medium">Industries to avoid</p>
                <Controller
                  control={control}
                  name="excluded_industries"
                  render={({ field }) => (
                    <ChipsInput
                      label="Industries to avoid"
                      values={field.value}
                      onChange={field.onChange}
                      placeholder="e.g. Gambling"
                      max={30}
                    />
                  )}
                />
              </div>
              <div className="space-y-2">
                <p className="text-[15px] font-medium">Visa / work authorization</p>
                <Controller
                  control={control}
                  name="work_authorization"
                  render={({ field }) => (
                    <div className="space-y-2">
                      {field.value.length > 0 && (
                        <ul aria-label="Work authorization" className="flex flex-wrap gap-2">
                          {field.value.map((a) => (
                            <li
                              key={a.country_code}
                              className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[13px]"
                            >
                              {a.country_code} ·{" "}
                              {AUTH_STATUS.find((s) => s.value === a.status)?.label}
                              <button
                                type="button"
                                className="underline"
                                aria-label={`Remove ${a.country_code}`}
                                onClick={() =>
                                  field.onChange(
                                    field.value.filter((x) => x.country_code !== a.country_code),
                                  )
                                }
                              >
                                Remove
                              </button>
                            </li>
                          ))}
                        </ul>
                      )}
                      <div className="flex flex-wrap gap-2">
                        <select
                          aria-label="Country"
                          value={authCountry}
                          onChange={(e) => setAuthCountry(e.target.value)}
                          className="border-input bg-background h-11 rounded-md border px-3 text-[15px]"
                        >
                          {AUTH_COUNTRIES.map((c) => (
                            <option key={c}>{c}</option>
                          ))}
                        </select>
                        <select
                          aria-label="Status"
                          value={authStatus}
                          onChange={(e) => setAuthStatus(e.target.value)}
                          className="border-input bg-background h-11 rounded-md border px-3 text-[15px]"
                        >
                          {AUTH_STATUS.map((s) => (
                            <option key={s.value} value={s.value}>
                              {s.label}
                            </option>
                          ))}
                        </select>
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() =>
                            field.onChange([
                              ...field.value.filter((x) => x.country_code !== authCountry),
                              {
                                country_code: authCountry,
                                status:
                                  authStatus as PreferencesFormValues["work_authorization"][number]["status"],
                              },
                            ])
                          }
                        >
                          Add
                        </Button>
                      </div>
                    </div>
                  )}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="notice">Notice period (days)</Label>
                <Input
                  id="notice"
                  inputMode="numeric"
                  className="max-w-[160px]"
                  placeholder="Any"
                  aria-invalid={!!errors.notice_period_days}
                  {...register("notice_period_days")}
                />
                {errors.notice_period_days && (
                  <p className="text-destructive text-[13px]">
                    {errors.notice_period_days.message}
                  </p>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      <section aria-labelledby="bar-heading" className="space-y-4">
        <div className="flex items-baseline justify-between">
          <h2 id="bar-heading" className="text-[17px] font-semibold">
            Match bar
          </h2>
          <span data-testid="threshold-value" className="text-[40px] font-semibold tabular-nums">
            {threshold}%
          </span>
        </div>
        <div role="group" aria-label="Match bar presets" className="flex flex-wrap gap-2">
          {THRESHOLD_PRESETS.map((t) => (
            <Toggle
              key={t}
              pressed={threshold === t}
              onClick={() => setValue("match_threshold", t, { shouldDirty: true })}
            >
              {t}%
            </Toggle>
          ))}
        </div>
        <Slider
          aria-label="Match bar"
          min={0}
          max={100}
          step={1}
          value={[threshold]}
          onValueChange={([v]) => setValue("match_threshold", v, { shouldDirty: true })}
        />
        <div className="text-muted-foreground flex justify-between text-[13px]">
          <span>More jobs</span>
          <span>Fewer, better jobs</span>
        </div>
        <ThresholdPreviewLine threshold={threshold} max={maxJobs} />
      </section>

      <section aria-labelledby="digest-heading" className="space-y-5">
        <h2 id="digest-heading" className="text-[17px] font-semibold">
          Your digest
        </h2>
        <div className="space-y-2">
          <p id="per-email-label" className="text-[15px] font-medium">
            Jobs per email
          </p>
          <Controller
            control={control}
            name="max_jobs_per_digest"
            render={({ field }) => (
              <div role="group" aria-labelledby="per-email-label" className="flex gap-2">
                {MAX_JOBS_OPTIONS.map((n) => (
                  <Toggle key={n} pressed={field.value === n} onClick={() => field.onChange(n)}>
                    Up to {n}
                  </Toggle>
                ))}
              </div>
            )}
          />
          <p className="text-muted-foreground text-[13px]">Never padded: fewer is fine.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="delivery-time">Arrives at</Label>
            <Input id="delivery-time" type="time" step={900} {...register("delivery_time")} />
            {errors.delivery_time && (
              <p className="text-destructive text-[13px]">{errors.delivery_time.message}</p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="timezone">Time zone</Label>
            <select
              id="timezone"
              className="border-input bg-background h-11 w-full rounded-md border px-3 text-[15px]"
              {...register("timezone")}
            >
              {timezones(timezone).map((tz) => (
                <option key={tz} value={tz}>
                  {tz}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="space-y-2">
          <Label htmlFor="frequency">How often</Label>
          <select
            id="frequency"
            className="border-input bg-background h-11 w-full max-w-xs rounded-md border px-3 text-[15px]"
            {...register("frequency")}
          >
            <option value="daily">Every day</option>
            <option value="weekdays">Weekdays</option>
            <option value="weekly">Weekly</option>
          </select>
        </div>
      </section>

      <section
        aria-labelledby="tailor-heading"
        className="flex items-start justify-between gap-6 rounded-lg border px-5 py-4"
      >
        <div className="space-y-1">
          <h2 id="tailor-heading" className="text-[17px] font-semibold">
            Tailored resume for each job
          </h2>
          <p className="text-muted-foreground text-[13px]">
            Reorders and rewrites your real experience to fit each role. PDF and DOCX. Never adds
            anything you haven&apos;t done.
          </p>
        </div>
        <Controller
          control={control}
          name="tailored_resumes_enabled"
          render={({ field }) => (
            <Switch
              aria-label="Tailored resume for each job"
              checked={field.value}
              onCheckedChange={field.onChange}
            />
          )}
        />
      </section>

      <section
        aria-labelledby="outreach-heading"
        className="flex items-start justify-between gap-6 rounded-lg border px-5 py-4"
      >
        <div className="space-y-1">
          <h2 id="outreach-heading" className="text-[17px] font-semibold">
            Cover letter and LinkedIn note drafts
          </h2>
          <p className="text-muted-foreground text-[13px]">
            Drafts you can copy from a job&apos;s page, built only from your real experience. We
            never send anything for you.
          </p>
        </div>
        <Controller
          control={control}
          name="outreach_drafts_enabled"
          render={({ field }) => (
            <Switch
              aria-label="Cover letter and LinkedIn note drafts"
              checked={field.value}
              onCheckedChange={field.onChange}
            />
          )}
        />
      </section>

      <section
        aria-labelledby="alerts-heading"
        className="flex items-start justify-between gap-6 rounded-lg border px-5 py-4"
      >
        <div className="space-y-1">
          <h2 id="alerts-heading" className="text-[17px] font-semibold">
            Instant alerts for top matches
          </h2>
          <p className="text-muted-foreground text-[13px]">
            Email a job on its own, right after we find it, when it scores{" "}
            {Math.max(initial.alert_threshold, threshold)}% or more. Early applicants hear back more
            often. At most 3 a day, never repeated in your digest.
          </p>
        </div>
        <Controller
          control={control}
          name="instant_alerts_enabled"
          render={({ field }) => (
            <Switch
              aria-label="Instant alerts for top matches"
              checked={field.value}
              onCheckedChange={field.onChange}
            />
          )}
        />
      </section>

      {error && (
        <p role="alert" className="text-destructive text-[15px]">
          {error}
        </p>
      )}

      <div className="flex items-center justify-between border-t pt-6">
        {onBack ? (
          <Button type="button" variant="ghost" onClick={onBack}>
            Back
          </Button>
        ) : (
          <span />
        )}
        <Button type="submit" disabled={submitting}>
          {submitting ? "Saving…" : submitLabel}
        </Button>
      </div>
    </form>
  );
}
