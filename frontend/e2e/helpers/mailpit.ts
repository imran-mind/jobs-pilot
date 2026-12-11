/** Read captured email from Mailpit's HTTP API. */

const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";

export type MailSummary = {
  ID: string;
  Subject: string;
  To: { Address: string }[];
  Created: string;
};
export type MailMessage = MailSummary & { Text: string; HTML: string };

export async function listMessages(to: string): Promise<MailSummary[]> {
  const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${to}`)}`);
  if (!res.ok) throw new Error(`mailpit search failed: ${res.status}`);
  const body = (await res.json()) as { messages: MailSummary[] };
  return body.messages ?? [];
}

export async function readMessage(id: string): Promise<MailMessage> {
  const res = await fetch(`${MAILPIT}/api/v1/message/${id}`);
  if (!res.ok) throw new Error(`mailpit read failed: ${res.status}`);
  return (await res.json()) as MailMessage;
}

export async function deleteMessagesTo(to: string): Promise<void> {
  await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${to}`)}`, {
    method: "DELETE",
  });
}

/** Polls until a message to `to` matching `predicate` arrives (newest first). */
export async function waitForMessage(
  to: string,
  predicate: (m: MailSummary) => boolean = () => true,
  timeoutMs = 15_000,
): Promise<MailMessage> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const match = (await listMessages(to)).find(predicate);
    if (match) return readMessage(match.ID);
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`no email to ${to} within ${timeoutMs} ms`);
}

export function extractLinks(html: string): string[] {
  return [...html.matchAll(/href="([^"]+)"/g)].map((m) => m[1].replaceAll("&amp;", "&"));
}

export function extractCode(text: string): string {
  const match = text.match(/\b(\d{6})\b/);
  if (!match) throw new Error("no 6-digit code in email");
  return match[1];
}
