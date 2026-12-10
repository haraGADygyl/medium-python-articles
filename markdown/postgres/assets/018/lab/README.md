# Lab for 018 — Postgres JSONB vs. MongoDB at 100 million documents

Host: Ryzen 5 3600 (6C/12T), 31 GB RAM, Samsung 980 1 TB NVMe (DRAM-less TLC), Docker 29, cgroup v2.
PostgreSQL 18.7 (`postgres:18.7`), MongoDB 9.0.9 (`mongo:9.0.9`, single-node replica set `rs0`).
Python 3.12, psycopg 3.3.10, pymongo 4.20.2.

## Limits (identical for both, one database running at a time)

| | |
| --- | --- |
| CPU | `--cpuset-cpus 0,1,6,7`: 2 physical cores and their SMT siblings, one CCX. No `--cpus` quota (CFS throttling adds p99 spikes) |
| Memory | `--memory 4g --memory-swap 4g`; on cgroup v2 the page cache is charged to the container |
| Postgres | `shared_buffers=1GB`, `effective_cache_size=3GB`, `maintenance_work_mem=256MB`, `max_wal_size=4GB`, `synchronous_commit=on` (default), data checksums on (PG 18 default) |
| MongoDB | `--wiredTigerCacheSizeGB 1.5` (its default formula at 4 GB, set explicitly because MongoDB's docs say to in a container), snappy (default), writes `w:1, j:true` |
| Harness | `taskset -c 3,4,5,9,10,11` (the other CCX) |
| Disk | named volumes on the same NVMe, no I/O throttle |

`results/limits-*.txt` shows what each container saw (`memory.max`, `cpuset.cpus.effective`).

## Files

| File | What it does |
| --- | --- |
| `gen.py` | 100 chunks x 1M parcel documents (~660 bytes of JSON each), written twice from one random stream: `id<TAB>json` for COPY and raw BSON with `_id` and BSON dates for MongoDB. zstd-compressed, 22 GB in all, kept outside the repo |
| `containers.sh` | `docker run` with the limits above, schema / index creation, `rs.initiate` |
| `schema.sql` | `parcel (id bigint PRIMARY KEY, doc jsonb)` + expression index on `((doc->>'customer')::int), (doc->>'created_at') DESC`. MongoDB gets `{customer: 1, created_at: -1}` |
| `load.py` | 4 writers per 1M chunk. Postgres `COPY`, MongoDB `insert_many(ordered=False)` in 10k batches. Both indexes exist before the first row. Per-chunk time, WAL / journal bytes, real disk bytes from cgroup `io.stat`; Postgres runs `VACUUM (ANALYZE)` after each stage |
| `bench.py` | 6 clients, closed loop, 10 s warm-up + 30 s, 3 reps, median: `point` (PK lookup, uniform), `recent` (customer's 20 newest, uniform over 2M customers), `update` (set status + append a scan event), `scan` (count and avg weight per service, full scan, 1 client). Records p50/p99, disk KB read/written per op (cgroup), WAL / journal bytes per op, server CPU per op (cgroup `cpu.stat`), HOT % |
| `explain.py` | Plan for the `recent` query at each size |
| `stats-fix.sql` | Plan of the scan before and after `CREATE STATISTICS ... ON (doc->>'service')` |
| `run.sh` | The whole sequence for one database: 1M, 10M, 100M |

```bash
uv venv -p python3.12 .venv && uv pip install --python .venv/bin/python "psycopg[binary]" pymongo orjson
.venv/bin/python gen.py DATA_DIR 0 99 10        # ~25 min, 22 GB
./run.sh pg DATA_DIR                            # ~3.5 h
./run.sh mongo DATA_DIR                         # ~3 h
```

## Run notes

- The host was suspended for ~9 h during Postgres chunk 73. `time.perf_counter` does not advance in suspend, so
  that chunk's 152.1 s is valid; Postgres's own transaction age (wall clock) showed 9 h 22 min.
- `run.sh pg` ran the 1M and 10M scans, and the first 100M scan, **without** expression statistics: the planner
  estimated 100,026,535 groups and sorted every document through temp files. `bench-pg-100M-default-plan.txt`
  holds that run (scan 2,607 s, 472,661 MB read). `stats-fix.sql` then created the statistics object and
  `bench-pg-100M.txt` is a clean 3-rep rerun. The 1M / 10M Postgres scan numbers are therefore the slow plan.
- At 1M neither database was saturated (Postgres ~190%, MongoDB ~135-190% of 400%); the Python clients were.
  pymongo used ~1.8x the client CPU per op of psycopg. Compare server CPU per op there, not ops/s.

## Measured

Load (chunks; docs/s per chunk at 1M / 11M / 21M / 41M / 61M / 81M / 91M):

- Postgres: 99,154 / 40,723 / 13,943 / 10,052 / 10,882 / 6,877 / 6,634. 0 -> 100M in 9,249 s.
  Chunks 10-99: 9,134 s, WAL 453,025 MB, disk written 1,095,241 MB, read 398,034 MB. VACUUM (ANALYZE) 39 s.
- MongoDB: 151,906 / 56,366 / 17,985 / 14,613 / 9,673 / 8,108 / 7,393. 0 -> 100M in 8,266 s.
  Chunks 10-99: 8,115 s, journal 18,708 MB, disk written 831,425 MB, read 174,476 MB.

Size:

| docs | Postgres heap / pk / customer idx / total | MongoDB data (uncompressed) / _id / customer idx / total |
| --- | --- | --- |
| 1M | 879 / 34 / 63 / 975 MB | 229 (603) / 26 / 37 / 292 MB |
| 10M | 8,977 / 342 / 613 / 9,932 MB | 2,310 (6,051) / 281 / 561 / 3,151 MB |
| 100M | 87,821 / 3,420 / 6,248 / 97,489 MB | 22,756 (60,339) / 2,684 / 3,373 / 28,812 MB |

Average document after the benchmarks: 837 bytes as JSONB, 714 bytes as JSON text. Never TOASTed (< 2 kB).
WiredTiger: `block_compressor=snappy`, `leaf_page_max=32KB`.

Benchmarks at 100M (median of 3):

| | Postgres | MongoDB |
| --- | --- | --- |
| point | 10,927 ops/s, p50 0.53, p99 1.02 ms, 15.1 KB read/op, 116 µs CPU/op | 8,644 ops/s, p50 0.67, p99 1.28 ms, 40.5 KB read/op, 238 µs CPU/op |
| recent | 1,420 ops/s, p50 4.19, p99 6.29 ms, 164 KB read/op, 682 µs CPU/op | 1,104 ops/s, p50 5.26, p99 8.61 ms, 536 KB read/op, 1,985 µs CPU/op |
| update | 690 ops/s, p50 8.62, p99 15.03 ms, WAL 18,761 B/op, 25.5 KB written/op, HOT 0% | 656 ops/s, p50 7.16, p99 65.79 ms, journal 561 B/op, 31.0 KB written/op |
| scan | 72.8 s, 87,589 MB read, 121 CPU-s (default plan: 2,607 s, 472,661 MB) | 113.8 s, 25,004 MB read, 89 CPU-s |

At 1M (in memory), server CPU per op: point 59 vs 70 µs, recent 57 vs 103 µs, update 140 vs 489 µs (Postgres vs
MongoDB); log bytes per update 1,185 vs 559. At 10M: update 603 vs 873 ops/s, WAL 21,862 vs journal 561 B/op.
