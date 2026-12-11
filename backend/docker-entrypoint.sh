#!/bin/sh
# Image contract: api | worker | cli <args>. exec so signals reach the Python process.
set -eu
cmd="${1:-api}"
[ "$#" -gt 0 ] && shift
case "$cmd" in
  api)
    # Proxy headers stay off: app.core.client_ip reads X-Forwarded-For with TRUSTED_PROXY_HOPS.
    exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8080}" \
      --no-proxy-headers --no-server-header --timeout-graceful-shutdown 8 "$@"
    ;;
  worker)
    exec python -m app.worker "$@"
    ;;
  cli)
    exec python -m app.cli "$@"
    ;;
  *)
    echo "usage: docker run IMAGE api | worker | cli <command>" >&2
    exit 64
    ;;
esac
