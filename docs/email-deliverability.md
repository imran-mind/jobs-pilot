# Email deliverability (Resend)

The digest is the product, so it has to land in the inbox, not in spam. This page covers the
one-time domain setup for production email via Resend and a checklist to verify it.
Local development uses Mailpit (`make up`, UI at http://localhost:8025) and needs none of this.

Deployment itself (Cloud Run, secrets) is described in `docs/deployment.md`.

## 1. Pick the sending domain and from address

- Send from a **subdomain** you control, e.g. `mail.<your-domain>`, so digest reputation is
  isolated from any personal mail on the root domain.
- From address: `JobPilot <digest@mail.<your-domain>>`. Set it with `EMAIL_FROM`.
- Use the same address for OTP sign-in codes and digests. Do not send from a free mailbox
  domain (gmail.com etc.): DMARC at those providers will reject it.

Production env (secrets come from Secret Manager, see `docs/deployment.md`):

```
EMAIL_PROVIDER=resend
RESEND_API_KEY=<secret>
EMAIL_FROM=JobPilot <digest@mail.example.com>
APP_BASE_URL=https://<app url>     # used to build feedback / unsubscribe links
```

## 2. Add the domain in Resend

Resend dashboard → Domains → Add domain → `mail.<your-domain>` (pick the region closest to
users). Resend then shows the exact DNS records to add. Add them at your DNS provider:

| Record | Type | Purpose |
|---|---|---|
| `send.mail.<domain>` MX | MX | Return path (bounces) for SPF alignment |
| `send.mail.<domain>` | TXT | **SPF**: `v=spf1 include:amazonses.com ~all` (copy Resend's value exactly) |
| `resend._domainkey.mail.<domain>` | TXT | **DKIM** public key (copy Resend's value exactly) |
| `_dmarc.<domain>` (or `_dmarc.mail.<domain>`) | TXT | **DMARC** policy, see below |

Wait until Resend shows the domain as **Verified** (usually minutes, up to a few hours).

### DMARC

Start in monitoring mode, then tighten once reports look clean:

```
v=DMARC1; p=none; rua=mailto:dmarc@<your-domain>; adkim=r; aspf=r
```

After two clean weeks, move to `p=quarantine`, and later `p=reject`.

## 3. What the app already does

- **List-Unsubscribe** and **List-Unsubscribe-Post: List-Unsubscribe=One-Click** headers on
  every digest and nudge (RFC 8058). Gmail and Yahoo require these for bulk senders.
  The URL is a signed link to `POST /api/v1/email/unsubscribe`, which pauses the agent's email
  without sign-in. `GET` on the same URL shows a confirmation page.
- A visible unsubscribe and "pause for a week" link in every footer.
- Plain-text alternative part for every HTML email.
- No tracking pixels and no link redirect wrappers; links go straight to the app or the job.
- Signed links expire after `SIGNED_LINK_TTL_DAYS` (default 14).

Preview a digest locally without sending: `uv run python -m app.cli email-preview digest --fixture ravi --out /tmp/digest.html` (from `backend/`).

## 4. Verification checklist

Run after the domain is verified and the app is deployed:

- [ ] Resend shows the domain as Verified (SPF + DKIM green).
- [ ] `dig TXT _dmarc.<domain>` returns the DMARC record.
- [ ] Get a test address from https://www.mail-tester.com, add it to `ALLOWED_EMAILS`
      temporarily, and request a sign-in code for it. Mail-tester scores the OTP email;
      the score should be **9/10 or higher**. Remove the address afterwards.
- [ ] Trigger a digest for your own account ("Run now" on the dashboard, or
      `uv run python -m app.cli run-digest --user <id>`) and check it arrives in the inbox.
- [ ] In Gmail, "Show original" on a received digest shows `SPF: PASS`, `DKIM: PASS`,
      `DMARC: PASS`.
- [ ] Gmail shows the native "Unsubscribe" link next to the sender; clicking it pauses the
      agent (dashboard shows "Paused").
- [ ] Feedback links ("Good fit", "Not for me") open the thanks page and record feedback.
- [ ] OTP sign-in code email also passes SPF/DKIM/DMARC.

## 5. If mail goes to spam

- Check mail-tester's report first: it names the failing check.
- Missing DKIM/SPF alignment usually means the DNS records were added on the wrong host
  (e.g. on the root domain instead of `mail.`).
- Keep volume low and steady; one digest per user per day is well within a new domain's limits.
- Ask the recipient to move one digest to the inbox and add the sender to contacts.
