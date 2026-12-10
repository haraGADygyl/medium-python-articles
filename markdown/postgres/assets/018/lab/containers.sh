#!/usr/bin/env bash
# Start one database at a time with identical limits.
# Usage: ./containers.sh pg | mongo | rm-pg | rm-mongo
#
# Both get the same 2 physical cores (Ryzen 5 3600: CPUs 0,1 and their SMT siblings 6,7, one CCX),
# 4 GB of memory with no swap (on cgroup v2 the page cache counts toward it), and a named volume
# on the same NVMe. The harness runs on the other CCX (3,4,5,9,10,11).
set -euo pipefail
cd "$(dirname "$0")"

LIMITS=(--cpuset-cpus 0,1,6,7 --memory 4g --memory-swap 4g)

case "${1:-}" in
  pg)
    docker run -d --name lab018-pg "${LIMITS[@]}" --shm-size 1g \
      -e POSTGRES_PASSWORD=lab -p 55418:5432 -v lab018-pgdata:/var/lib/postgresql \
      postgres:18.7 \
      -c shared_buffers=1GB -c effective_cache_size=3GB \
      -c maintenance_work_mem=256MB -c max_wal_size=4GB -c track_io_timing=on
    until docker exec lab018-pg pg_isready -U postgres -q; do sleep 1; done
    docker cp schema.sql lab018-pg:/schema.sql
    docker exec lab018-pg psql -U postgres -X -q -f /schema.sql
    ;;
  mongo)
    docker run -d --name lab018-mongo "${LIMITS[@]}" \
      -p 27418:27017 -v lab018-mongodata:/data/db \
      mongo:9.0.9 --replSet rs0 --bind_ip_all --wiredTigerCacheSizeGB 1.5
    until docker exec lab018-mongo mongosh --quiet --eval 'db.runCommand({ping: 1}).ok' >/dev/null 2>&1; do sleep 1; done
    docker exec lab018-mongo mongosh --quiet --eval \
      'rs.initiate({_id: "rs0", members: [{_id: 0, host: "localhost:27017"}]})'
    until docker exec lab018-mongo mongosh --quiet --eval 'db.hello().isWritablePrimary' | grep -q true; do sleep 1; done
    docker exec lab018-mongo mongosh --quiet lab --eval \
      'db.createCollection("parcel"); db.parcel.createIndex({customer: 1, created_at: -1}, {name: "parcel_customer_recent"})'
    ;;
  rm-pg)    docker rm -f lab018-pg && docker volume rm lab018-pgdata ;;
  rm-mongo) docker rm -f lab018-mongo && docker volume rm lab018-mongodata ;;
  *) echo "usage: $0 pg | mongo | rm-pg | rm-mongo" >&2; exit 2 ;;
esac
