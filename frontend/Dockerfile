# syntax=docker/dockerfile:1.7
# JobPilot web: Next.js standalone server on $PORT.
# API_ORIGIN (build arg) is the backend origin that /api/* is rewritten to; Next bakes
# rewrites in at build time, so each environment builds its own image.

FROM node:22-alpine AS base
ENV NEXT_TELEMETRY_DISABLED=1
# Optional build secret `extra_ca` for builds behind a TLS-inspecting proxy (unused in CI).
ENV CA_HOOK='if [ -f /run/secrets/extra_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/extra_ca; fi'

FROM base AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=secret,id=extra_ca,required=false \
    eval "$CA_HOOK" && corepack enable && corepack prepare --activate \
 && pnpm install --frozen-lockfile

FROM base AS build
WORKDIR /app
ARG API_ORIGIN
RUN test -n "$API_ORIGIN" || (echo "build arg API_ORIGIN is required" >&2; exit 1)
ENV API_ORIGIN=$API_ORIGIN \
    NEXT_OUTPUT=standalone
COPY --from=deps /app/node_modules ./node_modules
COPY --from=deps /root/.cache/node/corepack /root/.cache/node/corepack
COPY . .
RUN corepack enable && pnpm build

FROM base AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=8080
RUN addgroup -S -g 10001 web && adduser -S -u 10001 -G web web
COPY --from=build --chown=web:web /app/.next/standalone ./
COPY --from=build --chown=web:web /app/.next/static ./.next/static
USER 10001
EXPOSE 8080
CMD ["node", "server.js"]
