/** Shared by the server page and the client component (no "use client" here). */
export type ThanksKind =
  "good_fit" | "not_for_me" | "applied" | "paused" | "unsubscribed" | "expired" | "invalid";

const KINDS: readonly ThanksKind[] = [
  "good_fit",
  "not_for_me",
  "applied",
  "paused",
  "unsubscribed",
  "expired",
  "invalid",
];

export function toKind(value: string | undefined): ThanksKind {
  return KINDS.includes(value as ThanksKind) ? (value as ThanksKind) : "invalid";
}
