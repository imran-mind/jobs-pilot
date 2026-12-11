# Frontend (Next.js + TypeScript)

Read the root `CLAUDE.md` first, then `docs/ui-guidelines.md`. This file adds frontend-specific rules.

## Stack

Next.js (App Router, latest stable) · React · TypeScript strict · Tailwind CSS · shadcn/ui (Radix primitives) · TanStack Query · React Hook Form + Zod · `openapi-typescript` + `openapi-fetch` for the typed API client · `next/font` Inter · lucide-react icons.
Tests: Vitest + jsdom + React Testing Library + `@testing-library/user-event` + MSW · Playwright for e2e.

Next.js ships version-matched docs in `node_modules/next/dist/docs/`. Read the relevant page there before using an API you're unsure of; don't rely on memory of older versions.

## Commands (run from `frontend/`)

```bash
pnpm install
pnpm dev                  # :3000, proxies /api/* to the backend (BACKEND_URL, default http://localhost:8000)
pnpm lint && pnpm typecheck
pnpm test                 # vitest
pnpm test:e2e             # playwright (expects the stack; prefer `make e2e` from root)
pnpm gen:types            # regenerate src/lib/api/schema.d.ts from the backend OpenAPI
```

## Layout

```
src/app/(auth)/sign-in/page.tsx
src/app/(onboarding)/onboarding/{upload,profile,preferences}/page.tsx
src/app/(app)/layout.tsx              # top nav shell, requires session
src/app/(app)/{matches,matches/[matchId],profile,digests,settings}/page.tsx
src/app/feedback/thanks/page.tsx      # landing after email feedback click
src/components/ui/                    # shadcn primitives (generated, lightly themed)
src/components/<feature>/             # feature components
src/lib/api/{client.ts,schema.d.ts}   # typed client; schema.d.ts is generated, never hand-edited
src/lib/hooks/use-*.ts                # TanStack Query hooks
src/lib/{format.ts,constants.ts}
src/middleware.ts                     # redirect to /sign-in when no session cookie
tests/{unit,mocks}/                   # vitest + msw
e2e/                                  # playwright specs, fixtures, helpers
```

## Rules

- All backend calls go through `src/lib/api/client.ts` (`openapi-fetch` typed with `schema.d.ts`) wrapped in TanStack Query hooks. No ad-hoc `fetch`.
- `next.config.ts` rewrites `/api/:path*` → `${BACKEND_URL}/api/:path*` so cookies are same-origin. Never call the backend URL directly from the browser.
- Route protection: `middleware.ts` checks the session cookie exists; pages also handle `401` from the API by redirecting to `/sign-in`.
- Onboarding guard: `(app)` layout redirects to the user's `onboarding_step` until it is `done`.
- Long-running actions (build profile, tailor resume, paste job) poll `GET /agent-runs/{id}` with `refetchInterval` until a terminal status; show step text.
- Uploads: `FormData` via the client; validate type/size client-side too (PDF/DOCX ≤ 5 MB).
- Keep components presentational where possible; data hooks at page/container level.
- Follow the mockup copy exactly unless the story says otherwise.
- Accessibility is required, not optional (see `docs/conventions.md`). Playwright tests use roles/labels, so accessible markup also keeps e2e stable.

## Testing

- Each feature component: Vitest tests for loading / empty / error / success states and key interactions.
- MSW handlers typed from `schema.d.ts` in `tests/mocks/handlers.ts`; fixtures use the "Ravi Menon" persona.
- A new user flow gets a Playwright spec in `e2e/` (see `docs/testing.md` for the core journeys).
