"""Run the same four operations against either database, 3 repetitions each.

  point   fetch one parcel by primary key, ids uniform over the whole collection
  recent  a customer's 20 newest parcels (compound index, sort, limit 20), customers uniform
  update  set status and append one scan event to the nested array, by primary key
  scan    count and average weight per service over every document (full scan, one client)

point/recent/update: 6 client processes, closed loop, WARMUP s then SECONDS s measured.
Every result is returned as raw bytes (doc::text / RawBSONDocument) so the client never parses.

Usage: python bench.py pg|mongo DOCS_MILLIONS [SECONDS] [WARMUP] [REPS]
"""

import random
import statistics
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Pool

from common import cgroup_cpu_s, cgroup_io, log_bytes, mongo_parcels, pg_connect

CLIENTS = 6
CUSTOMERS = 2_000_000
SCAN_AT = "2026-12-01T00:00:00.000Z"
SCAN_AT_DATE = datetime(2026, 12, 1, tzinfo=timezone.utc)

PG_SQL = {
    "point": "SELECT doc::text FROM parcel WHERE id = %s",
    "recent": """SELECT doc::text FROM parcel
                 WHERE (doc->>'customer')::int = %s
                 ORDER BY doc->>'created_at' DESC LIMIT 20""",
    "update": """UPDATE parcel
                 SET doc = jsonb_set(doc, '{events}',
                                     (doc->'events') || jsonb_build_object(
                                         'at', %s::text, 'code', 'HUB_IN', 'hub', %s::text))
                           || '{"status": "in_transit"}'
                 WHERE id = %s""",
}
PG_SCAN = """SELECT doc->>'service', count(*), round(avg((doc->>'weight_g')::int))
             FROM parcel GROUP BY 1 ORDER BY 1"""
MONGO_SCAN = [{"$group": {"_id": "$service", "n": {"$sum": 1},
                          "avg_weight": {"$avg": "$weight_g"}}},
              {"$sort": {"_id": 1}}]


def pg_op(test: str, cur, rng: random.Random, docs: int) -> None:
    """One Postgres operation, rows fetched to the client."""
    if test == "point":
        cur.execute(PG_SQL["point"], (rng.randint(1, docs),))
        cur.fetchall()
    elif test == "recent":
        cur.execute(PG_SQL["recent"], (rng.randint(1, CUSTOMERS),))
        cur.fetchall()
    else:
        cur.execute(PG_SQL["update"],
                    (SCAN_AT, f"HUB-{rng.randint(1, 180):03d}", rng.randint(1, docs)))


def mongo_op(test: str, parcels, rng: random.Random, docs: int) -> None:
    """One MongoDB operation, documents fetched to the client."""
    if test == "point":
        parcels.find_one({"_id": rng.randint(1, docs)})
    elif test == "recent":
        list(parcels.find({"customer": rng.randint(1, CUSTOMERS)})
             .sort("created_at", -1).limit(20))
    else:
        parcels.update_one(
            {"_id": rng.randint(1, docs)},
            {"$set": {"status": "in_transit"},
             "$push": {"events": {"at": SCAN_AT_DATE, "code": "HUB_IN",
                                  "hub": f"HUB-{rng.randint(1, 180):03d}"}}})


def client(args: tuple[str, str, int, int, float, float]) -> tuple[int, list[int], float]:
    """Closed loop until `stop`; latencies (µs) are kept only after `measure_from`."""
    db, test, docs, seed, measure_from, stop = args
    rng = random.Random(seed)
    warm_ops, latencies = 0, []

    if db == "pg":
        conn = pg_connect()
        handle = conn.cursor()
        op = pg_op
    else:
        handle = mongo_parcels()
        op = mongo_op

    cpu_start = time.process_time()

    while (now := time.time()) < stop:
        began = time.perf_counter_ns()
        op(test, handle, rng, docs)
        elapsed = (time.perf_counter_ns() - began) // 1000

        if now >= measure_from:
            latencies.append(elapsed)
        else:
            warm_ops += 1

    return warm_ops, latencies, time.process_time() - cpu_start


def hot_counters() -> tuple[int, int]:
    """Postgres updates so far, and how many of them were HOT."""
    with pg_connect() as conn:
        row = conn.execute("""SELECT n_tup_upd, n_tup_hot_upd
                              FROM pg_stat_user_tables WHERE relname = 'parcel'""").fetchone()

    return int(row[0]), int(row[1])


def run_loop(db: str, test: str, docs: int, rep: int, seconds: int, warmup: int) -> dict:
    """Run CLIENTS clients for one test; return throughput, latency and per-op I/O."""
    log_start, (read_start, write_start) = log_bytes(db), cgroup_io(db)
    cpu_start = cgroup_cpu_s(db)
    hot_start = hot_counters() if db == "pg" and test == "update" else None
    start = time.time() + 1
    measure_from, stop = start + warmup, start + warmup + seconds
    jobs = [(db, test, docs, rep * 1000 + n, measure_from, stop) for n in range(CLIENTS)]

    with Pool(CLIENTS) as pool:
        results = pool.map(client, jobs)

    window = time.time() - start
    db_cpu = cgroup_cpu_s(db) - cpu_start
    time.sleep(1.5)
    read_end, write_end = cgroup_io(db)
    latencies = sorted(lat for _, lats, _ in results for lat in lats)
    all_ops = sum(warm for warm, _, _ in results) + len(latencies)
    row = {
        "ops_s": len(latencies) / seconds,
        "p50_ms": latencies[len(latencies) // 2] / 1000,
        "p99_ms": latencies[int(len(latencies) * 0.99)] / 1000,
        "read_kb_op": (read_end - read_start) / all_ops / 1024,
        "written_kb_op": (write_end - write_start) / all_ops / 1024,
        "log_b_op": (log_bytes(db) - log_start) / all_ops,
        "db_cpu_pct": 100 * db_cpu / window,
        "db_cpu_us_op": 1_000_000 * db_cpu / all_ops,
        "client_cpu_pct": 100 * sum(cpu for _, _, cpu in results) / window,
    }

    if hot_start:
        upd, hot = (end - begin for end, begin in zip(hot_counters(), hot_start))
        row["hot_pct"] = 100 * hot / upd if upd else 0.0

    return row


def run_scan(db: str) -> dict:
    """One full-scan aggregation; wall time and bytes read from disk."""
    read_start, _ = cgroup_io(db)
    cpu_start = cgroup_cpu_s(db)
    began = time.perf_counter()

    if db == "pg":
        with pg_connect() as conn:
            rows = conn.execute(PG_SCAN).fetchall()
    else:
        rows = list(mongo_parcels(raw=False).aggregate(MONGO_SCAN))

    seconds = time.perf_counter() - began
    read_end, _ = cgroup_io(db)

    return {"seconds": seconds, "read_mb": (read_end - read_start) / 1024 / 1024,
            "db_cpu_s": cgroup_cpu_s(db) - cpu_start, "groups": len(rows)}


def show(test: str, rep: str, row: dict) -> None:
    """One result line."""
    parts = "  ".join(f"{key} {value:,.2f}" for key, value in row.items())
    print(f"{test:7s} {rep:7s} {parts}", flush=True)


def main() -> None:
    db, docs = sys.argv[1], int(sys.argv[2]) * 1_000_000
    seconds = int(sys.argv[3]) if len(sys.argv) > 3 else 30
    warmup = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    reps = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    print(f"{db}: {docs:,} docs, {CLIENTS} clients, {warmup} s warm-up + {seconds} s, "
          f"{reps} reps", flush=True)
    collected: dict[str, list[dict]] = {}

    for rep in range(1, reps + 1):
        for test in ("point", "recent", "update"):
            row = run_loop(db, test, docs, rep, seconds, warmup)
            collected.setdefault(test, []).append(row)
            show(test, f"rep {rep}", row)

        row = run_scan(db)
        collected.setdefault("scan", []).append(row)
        show("scan", f"rep {rep}", row)

    for test, rows in collected.items():
        median = {key: statistics.median(r[key] for r in rows) for key in rows[0]}
        show(test, "median", median)


if __name__ == "__main__":
    main()
