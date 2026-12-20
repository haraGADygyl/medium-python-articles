"""Run one scenario: generator processes issue IDs at a fixed rate, then the
IDs go into Postgres (no unique key) and the duplicates are counted there.

  python3 run.py baseline                       8 holding generators, workers 1-8
  python3 run.py step naive|waiting|holding MS  clock ahead by MS, stepped back at t=10 s
  python3 run.py restart MS                     holding, step back MS, restart 0.5 s later
  python3 run.py samecfg RATE                   two generators, both worker 7
  python3 run.py handover plain|ceiling SKEW    A releases at t=10, B's clock SKEW ms behind
  python3 run.py outage                         ceiling lease, database paused 20 s at t=10
  python3 run.py cost                           unthrottled cost per ID
"""
import array
import random
import multiprocessing as mp
import os
import shutil
import signal
import statistics
import subprocess
import sys
import time

import psycopg

import idgen

RATE = 20_000
OUT = "out"


def drive(gen_factory, name: str, rate: int, start_at: float,
          stop_at: float, events: list[tuple[float, object]],
          poisson: bool = False) -> None:
    """Issue IDs at `rate` per second between start_at and stop_at
    (time.monotonic, shared by all processes); flush them every 50 ms.
    With poisson, requests arrive at random (exponential gaps) instead of
    on an even schedule."""
    while time.monotonic() < start_at:
        time.sleep(0.001)

    gen = gen_factory()
    path = f"{OUT}/{name}.bin"
    buf = array.array("q")
    issued = 0
    longest_call = 0.0
    longest_at = 0.0
    arrivals = random.Random()
    due = 0.0
    held_first = held_last = None
    flushed_at = time.monotonic()
    began = time.monotonic()
    events = sorted(events, key=lambda e: e[0])
    clock = gen.clock
    target = 0

    with open(path, "ab") as out:
        while (now := time.monotonic()) < stop_at:
            while events and now - start_at >= events[0][0]:
                events.pop(0)[1](gen)

            if poisson:
                while due <= now - began:
                    due += arrivals.expovariate(rate)
                    target += 1
            else:
                target = int(rate * (now - began))

            while issued < target:
                if clock.now_ms() < gen.last_ms:
                    t = time.monotonic() - start_at
                    held_first = t if held_first is None else held_first
                    held_last = t

                t0 = time.perf_counter()

                try:
                    snowflake = gen.next_id()
                except idgen.LeaseLost:
                    stop_at = 0
                    break

                took = time.perf_counter() - t0

                if took > longest_call:
                    longest_call = took
                    longest_at = time.monotonic() - took - start_at

                buf.append(snowflake)
                issued += 1

            if now - flushed_at > 0.05:
                buf.tofile(out)
                out.flush()
                buf = array.array("q")
                flushed_at = now

            time.sleep(0.0005)

        buf.tofile(out)

    held = "" if held_first is None else \
        f", clock behind last ID {held_first:.2f}-{held_last:.2f} s"
    print(f"  {name:<10} worker {gen.worker:>4}  issued {issued:>9,}  "
          f"longest next_id() {longest_call * 1000:8.1f} ms"
          f" (from t={longest_at:.2f} s){held}", flush=True)


def load_and_count(run: str) -> None:
    """COPY every process's IDs into one table and count the duplicates."""
    with psycopg.connect(idgen.DSN, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS issued")
        conn.execute("CREATE TABLE issued (proc text, id bigint)")

        with conn.cursor() as cur:
            for fname in sorted(os.listdir(OUT)):
                ids = array.array("q")

                with open(f"{OUT}/{fname}", "rb") as f:
                    ids.frombytes(f.read())

                with cur.copy("COPY issued (proc, id) FROM STDIN") as copy:
                    proc = fname.removesuffix(".bin")

                    for snowflake in ids:
                        copy.write_row((proc, snowflake))

        total, distinct = conn.execute(
            "SELECT count(*), count(DISTINCT id) FROM issued").fetchone()
        across = conn.execute("""
            SELECT count(*) FROM (
                SELECT id FROM issued GROUP BY id
                HAVING count(DISTINCT proc) > 1) d""").fetchone()[0]

    print(f"  {run}: {total:,} IDs, {distinct:,} distinct, "
          f"{total - distinct:,} duplicates ({across:,} IDs issued by two "
          f"processes)", flush=True)


def fresh_out() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)


def spawn(*procs: tuple) -> list[mp.Process]:
    started = []

    for target, args in procs:
        p = mp.Process(target=target, args=args)
        p.start()
        started.append(p)

    return started


def holding_at(worker: int, offset_ms: int = 0):
    return lambda: idgen.HoldingGenerator(worker, idgen.StepClock(offset_ms))


def baseline() -> None:
    fresh_out()
    t0 = time.monotonic() + 1
    procs = [(drive, (holding_at(w), f"gen-{w}", RATE, t0, t0 + 30, []))
             for w in range(1, 9)]

    for p in spawn(*procs):
        p.join()

    load_and_count("baseline, 8 generators x 20,000 IDs/s x 30 s")


GENERATORS = {"naive": idgen.NaiveGenerator,
              "waiting": idgen.WaitingGenerator,
              "holding": idgen.HoldingGenerator}


def step(kind: str, step_ms: int) -> None:
    """The clock runs step_ms ahead; at t=10 s NTP steps it back."""
    fresh_out()
    cls = GENERATORS[kind]
    t0 = time.monotonic() + 1
    factory = lambda: cls(7, idgen.StepClock(step_ms))  # noqa: E731
    events = [(10.0, lambda g: g.clock.step(-step_ms))]

    for p in spawn((drive, (factory, kind, RATE, t0, t0 + 30, events))):
        p.join()

    load_and_count(f"{kind}, clock stepped back {step_ms} ms at t=10 s")


def restart(step_ms: int) -> None:
    """Holding generator; the process restarts 0.5 s after the step."""
    fresh_out()
    t0 = time.monotonic() + 1
    first = (drive, (holding_at(7, step_ms), "before", RATE, t0, t0 + 10.5,
                     [(10.0, lambda g: g.clock.step(-step_ms))]))
    second = (drive, (holding_at(7, 0), "after", RATE, t0 + 10.5, t0 + 20,
                      []))

    for p in spawn(first, second):
        p.join()

    load_and_count(f"holding, step back {step_ms} ms at t=10 s, "
                   f"restart at t=10.5 s")


def samecfg(rate: int) -> None:
    """Two pods with the same worker ID; requests arrive at random."""
    fresh_out()
    t0 = time.monotonic() + 1
    procs = [(drive, (holding_at(7), name, rate, t0, t0 + 30, [], True))
             for name in ("pod-a", "pod-b")]

    for p in spawn(*procs):
        p.join()

    load_and_count(f"two pods configured as worker 7, {rate:,} IDs/s each")


def seed_leases(workers: list[int]) -> None:
    with psycopg.connect(idgen.DSN, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS worker_leases")
        conn.execute("""
            CREATE TABLE worker_leases (
                worker_id  int PRIMARY KEY CHECK (worker_id BETWEEN 0 AND 1023),
                owner      uuid,
                expires_at timestamptz NOT NULL DEFAULT '-infinity',
                ceiling_ms bigint NOT NULL DEFAULT 0
            )""")
        conn.execute("INSERT INTO worker_leases (worker_id) "
                     "SELECT unnest(%s::int[])", (workers,))


def leased(name: str, offset_ms: int, use_ceiling: bool, start_at: float,
           stop_at: float, release_at: float | None) -> None:
    """One pod: wait for a worker ID, issue until stop_at or release_at."""
    clock = idgen.StepClock(offset_ms)

    while time.monotonic() < start_at:
        time.sleep(0.001)

    lease = idgen.WorkerLease(clock, use_ceiling)
    waited = time.monotonic()
    gen = lease.acquire()
    got = time.monotonic() - start_at
    print(f"  {name:<10} got worker {gen.worker} at t={got:.2f} s after "
          f"{(time.monotonic() - waited):.2f} s, first ms "
          f"{max(clock.now_ms(), gen.last_ms) - idgen.true_ms():+d} "
          f"vs true time", flush=True)
    events = []

    if release_at is not None:
        events.append((release_at - start_at, lambda g: lease.release()))

    drive(lambda: gen, name, RATE, time.monotonic(), stop_at, events)

    if lease.renew_ms:
        print(f"  {name:<10} renewals {len(lease.renew_ms)}, p50 "
              f"{statistics.median(lease.renew_ms):.2f} ms", flush=True)


def handover(mode: str, skew_ms: int) -> None:
    fresh_out()
    seed_leases([7])
    use_ceiling = mode == "ceiling"
    t0 = time.monotonic() + 1
    pod_a = (leased, ("pod-a", 0, use_ceiling, t0, t0 + 30, t0 + 10))
    pod_b = (leased, ("pod-b", -skew_ms, use_ceiling, t0 + 0.5, t0 + 20,
                      None))

    for p in spawn(pod_a, pod_b):
        p.join()

    load_and_count(f"{mode} lease, A releases worker 7 at t=10 s, "
                   f"B's clock {skew_ms} ms behind")


def outage() -> None:
    """Ceiling lease, headroom 5 s; the database is frozen for 20 s."""
    fresh_out()
    seed_leases([7])
    t0 = time.monotonic() + 1
    procs = spawn((leased, ("pod-a", 0, True, t0, t0 + 40, None)))
    time.sleep(t0 + 10 - time.monotonic())
    subprocess.run(["docker", "pause", "sdi014-pg"], check=True)
    print("  database paused at t=10 s", flush=True)
    time.sleep(20)
    subprocess.run(["docker", "unpause", "sdi014-pg"], check=True)
    print("  database back at t=30 s", flush=True)

    for p in procs:
        p.join()

    load_and_count("ceiling lease, database paused t=10-30 s")


def cost() -> None:
    n = 2_000_000
    seed_leases([7])
    lease = idgen.WorkerLease(idgen.StepClock(), use_ceiling=True)
    cases = {
        "naive": idgen.NaiveGenerator(7, idgen.StepClock()),
        "holding": idgen.HoldingGenerator(7, idgen.StepClock()),
        "leased": lease.acquire(),
    }

    for name, gen in cases.items():
        runs = []

        for _ in range(5):
            t = time.perf_counter_ns()

            for _ in range(n):
                gen.next_id()

            runs.append((time.perf_counter_ns() - t) / n)

        print(f"  {name:<8} {statistics.median(runs):6.0f} ns per ID "
              f"(median of 5 x {n:,}), {1e9 / statistics.median(runs):,.0f} "
              f"IDs/s on one core", flush=True)


if __name__ == "__main__":
    mp.set_start_method("fork")
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    cmd, *args = sys.argv[1:]
    print(f"$ python3 run.py {' '.join(sys.argv[1:])}", flush=True)
    globals()[cmd](*[int(a) if a.lstrip("-").isdigit() else a for a in args])
