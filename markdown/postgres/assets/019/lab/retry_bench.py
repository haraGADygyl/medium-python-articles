"""Open-loop benchmark: orders arrive at a fixed average rate whether or not the database keeps up.

    python3 retry_bench.py [seconds] [rounds] [rates...]     # default: 60 3 20 50 200

16 workers, 40 ingredients, 30 dishes of 5 (bench_schema.sql). Arrivals and dishes are seeded, so every
strategy gets exactly the same orders. Latency runs from the order's arrival to its COMMIT.
"""
import collections
import itertools
import os
import pathlib
import random
import statistics
import subprocess
import sys
import threading
import time

import psycopg

PORT, NAME = os.environ.get("PORT", "55430"), os.environ.get("NAME", "pg-deadlock")
DSN = f"host=127.0.0.1 port={PORT} user=postgres password=lab dbname=postgres"
HERE = pathlib.Path(__file__).parent
WORKERS = 16
TAKE = "UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = %s"
LOCK = ("SELECT ingredient_id FROM pantry WHERE ingredient_id = ANY(%s) "
        "ORDER BY ingredient_id FOR NO KEY UPDATE")


def no_wait(attempt):
    return 0.0


def jitter(attempt):
    return random.uniform(0, min(2.0, 0.05 * 2 ** attempt))


STRATEGIES = {"blind retry": (False, no_wait), "retry + backoff": (False, jitter),
              "lock in order": (True, no_wait)}


def simulate(strategy, rate, seconds, seed):
    lock_first, pause = STRATEGIES[strategy]
    rng = random.Random(seed)
    arrivals, clock = [], 0.0
    while (clock := clock + rng.expovariate(rate)) < seconds:
        arrivals.append((clock, rng.randint(1, 30)))
    with psycopg.connect(DSN, autocommit=True) as conn:
        dishes = dict(conn.execute("SELECT dish_id, parts FROM dish").fetchall())
        conn.execute("VACUUM pantry")
    ticket, done, deadlocks = itertools.count(), [], []
    ready = threading.Barrier(WORKERS + 1)
    origin = 0.0

    def worker():
        with psycopg.connect(DSN, autocommit=True, prepare_threshold=1) as conn:
            for parts in dishes.values():   # warm the connection and the plans, changing nothing
                conn.execute(LOCK, (parts,))
            ready.wait()
            ready.wait()
            while (n := next(ticket)) < len(arrivals):
                due, dish = arrivals[n]
                time.sleep(max(0.0, origin + due - time.perf_counter()))
                for attempt in itertools.count(1):
                    if time.perf_counter() - origin > seconds:
                        return
                    try:
                        with conn.transaction():
                            if lock_first:
                                conn.execute(LOCK, (dishes[dish],))
                            for part in dishes[dish]:
                                conn.execute(TAKE, (part,))
                        break
                    except psycopg.errors.DeadlockDetected:
                        deadlocks.append(time.perf_counter() - origin)
                        time.sleep(pause(attempt))
                finished = time.perf_counter() - origin
                done.append((finished, finished - due))

    threads = [threading.Thread(target=worker) for _ in range(WORKERS)]
    for thread in threads:
        thread.start()
    ready.wait()
    origin = time.perf_counter()
    ready.wait()
    for thread in threads:
        thread.join()

    done = [d for d in done if d[0] <= seconds]
    deadlocks = [d for d in deadlocks if d <= seconds]
    prompt = sum(latency < 1 for _, latency in done)
    per_second = collections.Counter(int(at) for at, _ in done)
    return {"orders": len(arrivals), "done": len(done), "prompt": prompt, "deadlocks": len(deadlocks),
            "first": min(deadlocks, default=None),
            "p50": statistics.median(lat for _, lat in done) * 1000,
            "per_second": [per_second[s] for s in range(int(seconds))]}


def main():
    args = sys.argv[1:]
    seconds = float(args[0]) if args else 60.0
    rounds = int(args[1]) if len(args) > 1 else 3
    rates = [int(r) for r in args[2:]] or [20, 50, 200]
    subprocess.run(["docker", "exec", "-i", NAME, "psql", "-U", "postgres", "-Xq", "-v", "items=40"],
                   stdin=open(HERE / "bench_schema.sql"), stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True)
    for rate in rates:
        for round_no in range(1, rounds + 1):
            for strategy in STRATEGIES:
                r = simulate(strategy, rate, seconds, seed=rate * 100 + round_no)
                first = "-" if r["first"] is None else f"{r['first']:.0f}s"
                print(f"{rate:>4}/s round {round_no}  {strategy:<16} {r['done']:>6} of {r['orders']} done, "
                      f"{r['prompt']:>6} within 1 s ({100 * r['prompt'] / r['orders']:5.1f}%), "
                      f"{r['deadlocks']:>4} deadlocks, first at {first}, p50 {r['p50']:.1f} ms", flush=True)
                print("       per second:", *r["per_second"], flush=True)


main()
