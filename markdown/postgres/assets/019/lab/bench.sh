#!/usr/bin/env bash
# Same 30 dishes, 16 pgbench clients: recipe order + blind retry, against two ways of ordering the locks.
#   ./bench.sh [seconds] [rounds] [ingredients] [arrivals per second, 0 = as fast as possible]
set -euo pipefail
cd "$(dirname "$0")"
NAME="${NAME:-pg-deadlock}" SECS="${1:-60}" ROUNDS="${2:-3}" ITEMS="${3:-40}" RATE="${4:-0}"
EXTRA=(); [[ "$RATE" == 0 ]] || EXTRA=(-R "$RATE")
q() { docker exec -i "$NAME" psql -U postgres -XAtq "$@"; }
q -v items="$ITEMS" < bench_schema.sql >/dev/null
for f in recipe_order sorted_updates lock_first; do docker cp -q "$f.sql" "$NAME:/tmp/$f.sql"; done

one() { # label, script, deadlock_timeout, extra pgbench args
  local label="$1" script="$2" timeout="$3"; shift 3
  q -c "VACUUM pantry" 
  local before; before=$(q -c "SELECT deadlocks FROM pg_stat_database WHERE datname = 'postgres'")
  docker exec "$NAME" bash -c "rm -f /tmp/log.*"
  docker exec -e PGOPTIONS="-c deadlock_timeout=$timeout" "$NAME" pgbench -U postgres -n -M prepared \
    -c 16 -j 4 -T "$SECS" --max-tries=100 --log --log-prefix=/tmp/log "$@" -f "/tmp/$script.sql" postgres \
    > /tmp/pgbench.$$ 2>&1
  sleep 1.5
  local after; after=$(q -c "SELECT deadlocks FROM pg_stat_database WHERE datname = 'postgres'")
  local pct; pct=$(docker exec "$NAME" bash -c "cat /tmp/log.*" | awk '$3 ~ /^[0-9]+$/ {print $3/1000}' | sort -n |
    awk '{v[NR]=$1} END {printf "p50 %.1f  p99 %.1f  max %.1f ms", v[int(NR*.5)], v[int(NR*.99)], v[NR]}')
  printf '%-34s %8s tps  %5d deadlocks  %s  | %s\n' "$label" \
    "$(awk '/^tps/ {printf "%.0f", $3}' /tmp/pgbench.$$)" "$((after - before))" "$pct" \
    "$(grep -E 'retried|failed' /tmp/pgbench.$$ | tr '\n' ';' | sed 's/number of transactions //g')"
  rm -f /tmp/pgbench.$$
}

echo "# $ITEMS ingredients, rate $RATE tx/s (0 = closed loop), 16 clients, ${SECS}s per run"
for round in $(seq "$ROUNDS"); do
  echo "# round $round"
  one "recipe order + retry, 1s"     recipe_order   1s    "${EXTRA[@]}"
  one "recipe order + retry, 100ms"  recipe_order   100ms "${EXTRA[@]}"
  one "sorted updates"               sorted_updates 1s    "${EXTRA[@]}"
  one "lock first, ORDER BY"         lock_first     1s    "${EXTRA[@]}"
done
