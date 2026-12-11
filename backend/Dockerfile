# syntax=docker/dockerfile:1.7
# JobPilot backend: one image, three commands (see docs/hosting.md "Image contract").
#   docker run IMAGE api           FastAPI on $PORT (health: /api/v1/health)
#   docker run IMAGE worker        APScheduler worker, /healthz on $PORT, clean SIGTERM < 10 s
#   docker run IMAGE cli db-init   any `python -m app.cli` command
#
# Ubuntu base with a uv-managed CPython 3.13, so WeasyPrint gets a recent Pango.

FROM ubuntu:24.04 AS base
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8
# WeasyPrint runtime (Pango, HarfBuzz, fontconfig) + fonts used by resume and email templates.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates tini \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 fontconfig \
      fonts-inter fonts-dejavu-core fonts-liberation2 shared-mime-info \
 && rm -rf /var/lib/apt/lists/*

# Build stage only needs pip to fetch uv; the runtime Python is uv's standalone CPython.
FROM python:3.13-slim AS build
ARG UV_VERSION=0.9.*
# Optional build secret `extra_ca` (a CA bundle) for builds behind a TLS-inspecting proxy.
# Not needed in CI; unused when absent.
ENV CA_HOOK='if [ -f /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca PIP_CERT=/run/secrets/extra_ca; fi'
RUN --mount=type=secret,id=extra_ca,required=false \
    eval "$CA_HOOK" && pip install --no-cache-dir "uv==${UV_VERSION}"
ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
RUN --mount=type=secret,id=extra_ca,required=false \
    eval "$CA_HOOK" && uv python install 3.13
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv --mount=type=secret,id=extra_ca,required=false \
    eval "$CA_HOOK" && uv sync --locked --no-dev --no-install-project
COPY app ./app
COPY prompts ./prompts
RUN --mount=type=cache,target=/root/.cache/uv --mount=type=secret,id=extra_ca,required=false \
    eval "$CA_HOOK" && uv sync --locked --no-dev

FROM base AS runtime
COPY --from=build /opt/python /opt/python
COPY --from=build /app /app
COPY --chmod=0755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN useradd --system --uid 10001 --no-create-home --home-dir /app jobpilot
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENV=production \
    PORT=8080
WORKDIR /app
USER 10001
EXPOSE 8080
ENTRYPOINT ["tini", "--", "docker-entrypoint.sh"]
CMD ["api"]
