import { FeedbackThanks } from "@/components/feedback/thanks";
import { toKind } from "@/components/feedback/thanks-kind";

/** Public landing page for one-click links in emails (no sign-in needed). */
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const kind = toKind(typeof params.kind === "string" ? params.kind : undefined);
  const token = typeof params.token === "string" ? params.token : undefined;
  return <FeedbackThanks kind={kind} token={token} />;
}
