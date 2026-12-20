# Lab — 014, unique sortable IDs across 50 servers

Snowflake-style 64-bit IDs (41 bits of milliseconds since 2026-01-01, 10 of worker, 12 of
sequence) generated in Python processes; PostgreSQL holds the worker-ID leases and every
issued ID, so duplicates are counted with SQL. Python 3.12.3, `psycopg[binary]==3.3.10`,
`postgres:17.6`. Ryzen 5 3600, 32 GB, Ubuntu (Linux 7.0).

```bash
docker run -d --name sdi014-pg -e POSTGRES_PASSWORD=lab -e POSTGRES_DB=ids \
  -p 55414:5432 postgres:17.6
pip install "psycopg[binary]==3.3.10"
./runall.sh                 # every run below, about 25 minutes
python3 odds.py             # no database needed
```

## How it works

- Each generator process issues IDs at 20,000 a second (an even schedule; `samecfg` uses
  random, exponential gaps), appends them to `out/<name>.bin` every 50 ms, and the parent
  COPYs every file into `issued (proc, id)`, a table with **no unique key**. Duplicates are
  `count(*) - count(DISTINCT id)`.
- **The clock is not the machine's clock.** `StepClock` adds an offset to `time.time_ns()`, and
  a "step" changes the offset. Moving the real system clock would have moved everything else on
  the machine; building libfaketime was not possible here. From inside the process the effect
  is the same as an NTP step. Scenarios start with the clock *ahead* by the step and step it
  back to the true time at t=10 s.
- The lease (`WorkerLease`) renews every 2 s with a 10 s expiry; the ceiling is the holder's
  clock + 5 s. A clean release lowers the ceiling to the last millisecond used + 1. The
  handover runs seed a pool of one worker ID (7) so pod B must take pod A's.
- `outage` freezes the container with `docker pause` for 20 s.

## Experiments

| Experiment | Command | Output |
| --- | --- | --- |
| 8 generators, workers 1–8 | `run.py baseline` | `output-baseline.txt` |
| Naive, clock stepped back 50 / 500 / 2000 ms | `run.py step naive MS` | `output-step-naive-*.txt` |
| Waiting, 500 / 2000 ms | `run.py step waiting MS` | `output-step-waiting-*.txt` |
| Holding, 500 / 2000 ms | `run.py step holding MS` | `output-step-holding-*.txt` |
| Holding, restart 0.5 s after a 2 s step | `run.py restart 2000` (x3) | `output-restart-*.txt` |
| Two pods configured as worker 7 | `run.py samecfg 20000` / `200` (x3 each) | `output-samecfg-*.txt` |
| A duplicate against a primary key | `psql < pk.sql` after a `samecfg` run | `output-pk.txt` |
| Hash / IP worker IDs, 100,000 simulated deployments | `odds.py` | `output-odds.txt` |
| Plain lease, clean handover, B's clock 0/100/300/2000 ms behind | `run.py handover plain SKEW` | `output-handover-plain-*.txt` |
| Ceiling lease, same | `run.py handover ceiling SKEW` | `output-handover-ceiling-*.txt` |
| Ceiling lease, database frozen t=10–30 s | `run.py outage` | `output-outage.txt` |
| Cost per ID, unthrottled | `run.py cost` | `output-cost.txt` |

`output-baseline.txt`, `output-step-naive-50.txt`, `output-samecfg-200-*.txt` and
`output-outage.txt` are re-runs: the first baseline and 50 ms runs overlapped diagram
rendering, the first 200/s run paced both pods in lockstep, and the stall start time was added
to the outage output. `runall.log` is not kept; the runner's format changed between the two
rounds (the `from t=` field).

## Results

| Scenario | Duplicates |
| --- | --- |
| baseline, 4.8M IDs | 0 |
| naive, step 50 / 500 / 2000 ms | 919 / 8,669–9,140 (x3) / 35,623 |
| waiting, step 500 / 2000 ms | 0 (longest `next_id()` 500.1 / 1999.1 ms) |
| holding, step 500 / 2000 ms | 0 (longest call ≤ 1 ms) |
| holding + restart | 26,546–27,342 (x3) |
| same worker ID, 20,000/s | 529,732–530,648 of ~1.2M (x3) |
| same worker ID, 200/s random arrivals | 936–1,004 of ~12,000 (x3) |
| plain lease, skew 0 / 100 / 300 / 2000 ms | 0 / 729 / 4,149–5,244 (x3) / 34,092 |
| ceiling lease, skew 0 / 300 / 2000 ms | 0 / 0 (x3) / 0 |
| ceiling lease, database frozen 20 s | 0; no IDs from t=13.03 s for 19.0 s |

Odds: crc32(pod name) % 1024 collides in 70.5% of 50-pod deployments (birthday formula
70.4%); the low 10 bits of a pod IP in 95.7% under the model in `odds.py`. Cost: naive 473,
holding 627, leased 622 ns per ID; lease renewal p50 9.1–9.3 ms.

The article shows `CeilingGenerator`, which is `LeasedGenerator` with `use_ceiling=True` and
without the `lost` flag the lab uses to stop a generator after a release.
