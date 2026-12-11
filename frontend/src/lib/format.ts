/** Formatting helpers: dates, money and times, always explicit about timezone and currency. */

export type Money = {
  amount_min?: number | null;
  amount_max?: number | null;
  currency: string;
  period?: string | null;
};

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** "just now", "3 hours ago", "1 day ago", "2 weeks ago". */
export function relativeTime(iso: string | Date, now: Date = new Date()): string {
  const then = typeof iso === "string" ? new Date(iso) : iso;
  const diff = Math.max(0, now.getTime() - then.getTime());
  if (diff < HOUR) return "just now";
  if (diff < DAY) {
    const h = Math.floor(diff / HOUR);
    return `${h} hour${h === 1 ? "" : "s"} ago`;
  }
  const d = Math.floor(diff / DAY);
  if (d < 14) return `${d} day${d === 1 ? "" : "s"} ago`;
  const w = Math.floor(d / 7);
  if (d < 60) return `${w} weeks ago`;
  const m = Math.floor(d / 30);
  return `${m} months ago`;
}

function trimNumber(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1).replace(/\.0$/, "");
}

const SYMBOLS: Record<string, string> = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };

function compact(amount: number, currency: string): { value: string; unit: string } {
  if (currency === "INR") {
    if (amount >= 1_00_00_000) return { value: trimNumber(amount / 1_00_00_000), unit: " Cr" };
    if (amount >= 1_00_000) return { value: trimNumber(amount / 1_00_000), unit: " L" };
    return { value: amount.toLocaleString("en-IN"), unit: "" };
  }
  if (amount >= 1_000_000) return { value: trimNumber(amount / 1_000_000), unit: "M" };
  if (amount >= 1_000) return { value: trimNumber(amount / 1_000), unit: "k" };
  return { value: String(amount), unit: "" };
}

/** "₹48–62 L", "$150k–180k", "€70k", or null when nothing is known. */
export function formatMoney(money: Money | null | undefined): string | null {
  if (!money) return null;
  const { amount_min: min, amount_max: max, currency } = money;
  const symbol = SYMBOLS[currency] ?? `${currency} `;
  if (min == null && max == null) return null;
  if (min != null && max != null && min !== max) {
    const a = compact(min, currency);
    const b = compact(max, currency);
    if (a.unit === b.unit && currency === "INR") return `${symbol}${a.value}–${b.value}${b.unit}`;
    return `${symbol}${a.value}${a.unit}–${b.value}${b.unit}`;
  }
  const one = compact((min ?? max) as number, currency);
  return `${symbol}${one.value}${one.unit}`;
}

function tzAbbreviation(date: Date, timeZone: string): string {
  if (timeZone === "Asia/Kolkata") return "IST"; // Intl gives "GMT+5:30" for en-US
  const parts = new Intl.DateTimeFormat("en-US", { timeZone, timeZoneName: "short" }).formatToParts(
    date,
  );
  return parts.find((p) => p.type === "timeZoneName")?.value ?? timeZone;
}

/** "8:00 AM IST" for an instant shown in the user's timezone. */
export function formatLocalTime(iso: string | Date, timeZone: string): string {
  const date = typeof iso === "string" ? new Date(iso) : iso;
  const time = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(date);
  return `${time} ${tzAbbreviation(date, timeZone)}`;
}

/** "HH:MM" (24h, stored preference) → "8:00 AM". */
export function formatClock(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${suffix}`;
}

/** "Fri, 11 Dec" for a YYYY-MM-DD local date. */
export function formatLocalDate(ymd: string): string {
  const [y, mo, d] = ymd.split("-").map(Number);
  const date = new Date(Date.UTC(y, mo - 1, d));
  const opts = { timeZone: "UTC" } as const;
  const weekday = new Intl.DateTimeFormat("en-GB", { ...opts, weekday: "short" }).format(date);
  const dayMonth = new Intl.DateTimeFormat("en-GB", {
    ...opts,
    day: "numeric",
    month: "short",
  }).format(date);
  return `${weekday}, ${dayMonth}`;
}

export function initials(name: string | null | undefined, email?: string): string {
  const source = (name ?? "").trim() || (email ?? "").split("@")[0];
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  return (
    parts
      .slice(0, 2)
      .map((p) => p[0]?.toUpperCase())
      .join("") || "?"
  );
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2021-03" → "Mar 2021"; null → "Present" (for end dates). */
export function formatMonth(ym: string | null | undefined, empty = "Present"): string {
  if (!ym) return empty;
  const [y, m] = ym.split("-");
  const idx = Number(m) - 1;
  return idx >= 0 && idx < 12 ? `${MONTHS[idx]} ${y}` : y;
}

export function formatYears(years: number): string {
  if (years <= 0) return "under 1 yr";
  const rounded = years < 1 ? 1 : Math.round(years);
  return `${rounded} ${rounded === 1 ? "yr" : "yrs"}`;
}

const WORK_MODES: Record<string, string> = {
  remote: "Remote",
  hybrid: "Hybrid",
  onsite: "On-site",
};

/** "Northwind Pay · Bangalore, IN · Hybrid · ₹48–62 L"; skips unknowns and a mode the location already says. */
export function jobMetaLine(job: {
  company: string;
  location?: string | null;
  work_mode?: string | null;
  salary?: Money | null;
}): string {
  const parts = [job.company];
  if (job.location) parts.push(job.location);
  const mode = job.work_mode ? WORK_MODES[job.work_mode] : undefined;
  if (mode && !(job.location ?? "").toLowerCase().includes(mode.toLowerCase())) parts.push(mode);
  const salary = formatMoney(job.salary);
  if (salary) parts.push(salary);
  return parts.join(" · ");
}

/** "Tomorrow, 8:00 AM IST", "Today, 8:00 AM IST" or "Mon, 14 Dec, 8:00 AM IST" in the user's timezone. */
export function formatNextDigest(iso: string, timeZone: string, now: Date = new Date()): string {
  const ymd = (d: Date) => new Intl.DateTimeFormat("en-CA", { timeZone }).format(d);
  const when = new Date(iso);
  const day = ymd(when);
  const time = formatLocalTime(when, timeZone);
  if (day === ymd(now)) return `Today, ${time}`;
  if (day === ymd(new Date(now.getTime() + DAY))) return `Tomorrow, ${time}`;
  return `${formatLocalDate(day)}, ${time}`;
}

/** Dollars for AI usage: two decimals, "<$0.01" for tiny non-zero amounts. */
export function formatUsd(amount: number): string {
  if (amount > 0 && amount < 0.005) return "<$0.01";
  return `$${amount.toFixed(2)}`;
}

const GRAPH_LABELS: Record<string, string> = {
  profile_ingestion: "Reading your documents",
  job_ingestion: "Analysing jobs",
  matching: "Matching",
  score_job: "Pasted jobs",
  tailoring: "Tailored resumes",
  digest: "Digest emails",
};

export function usageGraphLabel(graph: string): string {
  return GRAPH_LABELS[graph] ?? "Other";
}

export function usageLine(costUsd: number): string {
  return `This month: ${formatUsd(costUsd)} in AI usage`;
}
