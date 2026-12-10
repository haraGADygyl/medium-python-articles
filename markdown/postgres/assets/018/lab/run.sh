#!/usr/bin/env bash
# The whole experiment for one database: grow 0 -> 1M -> 10M -> 100M, benchmark at each size.
# Usage: ./run.sh pg|mongo DATA_DIR
# Writes results/load-<db>.txt, results/bench-<db>-<N>M.txt, results/explain-<db>-<N>M.txt
set -euo pipefail
cd "$(dirname "$0")"
db=$1 data=$2
harness=(taskset -c 3,4,5,9,10,11 .venv/bin/python)
mkdir -p results

./containers.sh "$db" > /dev/null
docker exec "lab018-$db" sh -c 'cat /proc/cpuinfo | grep -c processor; cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/cpuset.cpus.effective' \
  > "results/limits-$db.txt"

: > "results/load-$db.txt"
stage() {  # first_chunk last_chunk millions
  "${harness[@]}" load.py "$db" "$data" "$1" "$2" | tee -a "results/load-$db.txt"
  "${harness[@]}" explain.py "$db" > "results/explain-$db-$3M.txt"
  "${harness[@]}" bench.py "$db" "$3" | tee "results/bench-$db-$3M.txt"
}

stage 0 0 1
stage 1 9 10
stage 10 99 100
docker stop "lab018-$db" > /dev/null
