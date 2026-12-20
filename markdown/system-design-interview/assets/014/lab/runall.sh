#!/usr/bin/env bash
# Every experiment in the article; about 25 minutes. Needs the sdi014-pg container.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PY:-python3}"
r() { local out="$1"; shift; "$PY" run.py "$@" | tee "$out"; }

r output-baseline.txt baseline
for ms in 50 500 2000; do r "output-step-naive-$ms.txt" step naive "$ms"; done
for i in 2 3; do r "output-step-naive-500-$i.txt" step naive 500; done
for ms in 500 2000; do r "output-step-waiting-$ms.txt" step waiting "$ms"; done
for ms in 500 2000; do r "output-step-holding-$ms.txt" step holding "$ms"; done
for i in 1 2 3; do r "output-restart-$i.txt" restart 2000; done
for i in 1 2 3; do r "output-samecfg-20000-$i.txt" samecfg 20000; done
for i in 1 2 3; do r "output-samecfg-200-$i.txt" samecfg 200; done
for s in 0 100 300 2000; do r "output-handover-plain-$s.txt" handover plain "$s"; done
for i in 2 3; do r "output-handover-plain-300-$i.txt" handover plain 300; done
for s in 0 300 2000; do r "output-handover-ceiling-$s.txt" handover ceiling "$s"; done
for i in 2 3; do r "output-handover-ceiling-300-$i.txt" handover ceiling 300; done
r output-outage.txt outage
r output-cost.txt cost
