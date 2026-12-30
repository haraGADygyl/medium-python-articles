# Lab for 019 — reading a deadlock report

PostgreSQL 18.7 in Docker on a Ryzen 5 3600, `shared_buffers=1GB`, default `deadlock_timeout` (1 s), port 55430.
Python 3.12, psycopg 3.2. The report shapes were also checked on 16.14 and 19.0.

    ./containers.sh up
    python3 scenarios.py            # every deadlock shape, with the server log it produced
    python3 test_fire_dish.py       # the fix, the retry, and the savepoint trap
    python3 test_lock_order.py      # fails if the ORDER BY is removed from the locking query
    python3 retry_bench.py          # 60 s x 3 rounds x 3 rates x 3 strategies, ~28 min
    ./bench.sh 60 3 40 50           # the pgbench cross-check
    ./bench.sh 20 1 400 0           # ten times the ingredients, as fast as possible
    ./containers.sh down

For another version: `NAME=pg19 PORT=55431 IMAGE=postgres:19 ./containers.sh up`, with the same `NAME` and
`PORT` on the script that follows.

| File | What it does |
| --- | --- |
| `schema.sql` | `ingredient` and `ingredient_use`, the article's tables |
| `scenarios.py` → `results/scenarios-{16,18,19}.txt` | Two real sessions per shape: opposite-order updates, bound parameters, tagged SQL, foreign key + `FOR UPDATE`, the same with `FOR NO KEY UPDATE`, the FK check waiting, unique index, DDL |
| `fire_dish.py`, `test_fire_dish.py` → `results/fire_dish.txt` | The article's function and its tests |
| `test_lock_order.py` → `results/lock_order.txt` | Checks that a waiting dish holds nothing yet; `--without-order-by` shows it failing (added 2026-12-30 after a reader's question) |
| `bench_schema.sql` | `:items` ingredients, 30 dishes of 5 in random recipe order |
| `retry_bench.py` → `results/retry_bench.txt` | Open-loop arrivals, 16 workers: blind retry, retry with jittered backoff, lock in order; per-second throughput |
| `bench.sh` + `recipe_order.sql`, `sorted_updates.sql`, `lock_first.sql` → `results/bench.txt`, `bench-400.txt` | The same idea in pgbench (`--max-tries=100`), also with `deadlock_timeout = 100ms` |
| `results/six-process-cycle.txt` | A report with six processes in the cycle |

## Measured

- Orders committed within 1 s of arriving, three rounds. 20/s: blind 100/100/100%, backoff 100/9/100%, ordered 100%.
  50/s: blind 3.4/12.1/34.7%, backoff 3.4/12.1/65.4%, ordered 100%. 200/s: blind 2.4/0.2/8.7%, backoff 2.4/3.8/12.7%,
  ordered 100%. No retry run that hit a deadlock recovered within its 60 s.
- pgbench at 50/s: recipe order finished 26-34 tps; `deadlock_timeout = 100ms` survived two rounds and collapsed in the
  third (24 tps, 614 deadlocks); both ordered variants 49-52 tps, p99 under 3 ms.
- 400 ingredients, closed loop: 0 deadlocks in every variant, 8,149-8,694 tps.
- Lock-first costs about 0.2 ms at the median (1.6 → 1.8 ms at 20/s).
- 16 and 18 print identical reports. 19.0 has `log_lock_waits` on by default and no longer prints the foreign key
  check's internal `SELECT ... FOR KEY SHARE` in CONTEXT.
- Without the `ORDER BY`, `test_lock_order.py` fails 10 of 10 rounds; with it, 10 of 10 pass. The 400 mixed dishes then
  take 405-426 attempts instead of exactly 400 (8 rounds each), mostly hidden by the retry.
- Retrying inside an open transaction (a savepoint) keeps the earlier locks: 4 attempts, 4 deadlocks.
