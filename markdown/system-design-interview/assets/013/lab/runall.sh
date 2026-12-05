#!/usr/bin/env bash
# Every run in the article, in order. Start fleet.py first.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-python3}"
$PY deliver.py shared --slow 0 > output-shared-noslow.txt
for i in 1 2 3; do
  for m in shared capped per-order per-customer; do
    $PY deliver.py "$m" > "output-$m-$i.txt"
  done
done
$PY deliver.py capped --slow 6 > output-capped-6slow.txt
