#!/usr/bin/env bash
# up: one throwaway Postgres for the lab; down: remove it. Image defaults to postgres:18.7.
set -euo pipefail
NAME="${NAME:-pg-deadlock}" IMAGE="${IMAGE:-postgres:18.7}" PORT="${PORT:-55430}"
case "${1:-}" in
  up)
    docker run -d --name "$NAME" -e POSTGRES_PASSWORD=lab -p "$PORT:5432" --shm-size=1g "$IMAGE" \
      -c shared_buffers=1GB -c max_connections=100 \
      -c "log_line_prefix=%m [%p] app=%a " >/dev/null
    until docker exec "$NAME" pg_isready -h 127.0.0.1 -U postgres -q; do sleep 0.3; done
    docker exec "$NAME" psql -U postgres -XAtc "select version()" ;;
  down) docker rm -fv "$NAME" ;;
  *) echo "usage: $0 up|down"; exit 1 ;;
esac
