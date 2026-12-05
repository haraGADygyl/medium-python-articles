"""Webhook delivery lab: one delivery service, four scheduling modes.

    python3 deliver.py shared            one queue, 50 workers
    python3 deliver.py capped            per-customer queues, round-robin,
                                         at most CAP in flight per customer
    python3 deliver.py per-order         capped, plus one event at a time
                                         per (customer, order)
    python3 deliver.py per-customer      capped, plus one event at a time
                                         per customer

Every mode replays the same seeded schedule: 75 orders a second for 60 s,
four events per order, 200 customers. Customer 0 is slow, customer 1 is
flaky, customer 2 sends 15% of all orders. Retries back off 1, 2, 4, 8, 16 s
(with jitter); after six attempts an event goes to the dead-letter list.
"""
import argparse
import asyncio
import json
import random
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass

import aiohttp

FLEET = "http://127.0.0.1:58613"
WORKERS = 50
CAP = 8
TIMEOUT = 10.0
BACKOFF = [1, 2, 4, 8, 16]
CUSTOMERS = 200
SLOW, FLAKY, BIG = 0, 1, 2
DRAIN_LIMIT = 120.0
SLOW_SET: set[int] = {SLOW}
RUN = uuid.uuid4().hex


@dataclass
class Event:
    """One webhook: the n-th change to an order, for one customer."""

    event_id: int
    customer: int
    order_id: int
    seq: int
    created: float
    attempts: int = 0


def make_schedule(orders_per_s: float, duration: float,
                  seed: int) -> list[Event]:
    """Seeded orders, four events each, 300 ms apart on average."""
    rng = random.Random(seed)
    weights = [3.0, 5.0, 15.0] + [77.0 / 197] * 197
    clock, order_id, raw = 0.0, 0, []

    while True:
        clock += rng.expovariate(orders_per_s)

        if clock >= duration:
            break

        customer = rng.choices(range(CUSTOMERS), weights)[0]
        at = clock

        for seq in range(1, 5):
            raw.append((at, customer, order_id, seq))
            at += rng.expovariate(1 / 0.3)

        order_id += 1

    raw.sort()

    return [Event(i, c, o, s, t) for i, (t, c, o, s) in enumerate(raw)]


def group_of(customer: int) -> str:
    """Which reporting group a customer belongs to."""
    if customer in SLOW_SET:
        return "slow"

    return {SLOW: "slow", FLAKY: "flaky", BIG: "big"}.get(customer, "healthy")


class Stats:
    """Latency from creation to a 2xx, and who is holding the workers."""

    def __init__(self, total: int, start: float) -> None:
        self.total = total
        self.start = start
        self.latency: dict[str, list[tuple[float, float]]] = defaultdict(list)
        self.dead: dict[str, int] = defaultdict(int)
        self.attempts = 0
        self.terminal = 0
        self.busy: dict[int, int] = defaultdict(int)
        self.busy_samples: list[tuple[int, int]] = []

    def now(self) -> float:
        """Seconds since the run started."""
        return time.monotonic() - self.start

    def delivered(self, event: Event) -> None:
        """A 2xx came back."""
        self.latency[group_of(event.customer)].append(
            (event.created, self.now() - event.created))
        self.terminal += 1

    def dead_letter(self, event: Event) -> None:
        """Out of attempts."""
        self.dead[group_of(event.customer)] += 1
        self.terminal += 1


async def post(session: aiohttp.ClientSession, event: Event,
               stats: Stats) -> bool:
    """One delivery attempt; True on a 2xx."""
    event.attempts += 1
    stats.attempts += 1
    stats.busy[event.customer] += 1
    body = {"run": RUN, "event_id": event.event_id,
            "order_id": event.order_id, "seq": event.seq}

    try:
        async with session.post(f"{FLEET}/hook/{event.customer}",
                                json=body) as resp:
            return resp.status < 300
    except (TimeoutError, aiohttp.ClientError):
        return False
    finally:
        stats.busy[event.customer] -= 1


def backoff_for(event: Event, rng: random.Random) -> float | None:
    """Seconds to wait before the next attempt, or None when out of tries."""
    if event.attempts > len(BACKOFF):
        return None

    return BACKOFF[event.attempts - 1] * rng.uniform(0.8, 1.2)


# ---- mode 1: one shared queue ------------------------------------------

async def shared_worker(queue: asyncio.Queue, session: aiohttp.ClientSession,
                        stats: Stats, rng: random.Random) -> None:
    """Take the oldest event, whoever it is for; retry by re-queueing."""
    loop = asyncio.get_running_loop()

    while True:
        event = await queue.get()

        if await post(session, event, stats):
            stats.delivered(event)
            continue

        delay = backoff_for(event, rng)

        if delay is None:
            stats.dead_letter(event)
        else:
            loop.call_later(delay, queue.put_nowait, event)


# ---- modes 2-4: per-customer lanes, round-robin --------------------------

class FairScheduler:
    """Per-customer queues served round-robin, CAP in flight per customer.

    key_of(event) names a sequencing key. Events that share a key go one at
    a time and in order: the key stays busy while its event is in flight or
    waiting out a backoff. Unordered mode gives every event its own key.
    """

    def __init__(self, cap: int, key_of: Callable[[Event], Hashable]) -> None:
        self.cap = cap
        self.key_of = key_of
        self.lanes: dict[Hashable, deque[Event]] = {}
        self.ready_keys: dict[int, deque[Hashable]] = defaultdict(deque)
        self.ready: set[Hashable] = set()
        self.busy: set[Hashable] = set()
        self.inflight: dict[int, int] = defaultdict(int)
        self.ring: deque[int] = deque()
        self.in_ring: set[int] = set()
        self.wake = asyncio.Event()

    def add(self, event: Event, front: bool = False) -> None:
        """Queue an event behind (or, for a retry, ahead of) its key."""
        key = self.key_of(event)
        lane = self.lanes.setdefault(key, deque())

        if front:
            lane.appendleft(event)
        else:
            lane.append(event)

        self._mark_ready(key, event.customer)

    def _mark_ready(self, key: Hashable, customer: int) -> None:
        if key in self.lanes and key not in self.busy and key not in self.ready:
            self.ready.add(key)
            self.ready_keys[customer].append(key)

        self._offer(customer)

    def _offer(self, customer: int) -> None:
        if (customer not in self.in_ring and self.ready_keys[customer]
                and self.inflight[customer] < self.cap):
            self.ring.append(customer)
            self.in_ring.add(customer)
            self.wake.set()

    async def take(self) -> Event:
        """Next customer in the ring, next ready key of that customer."""
        while not self.ring:
            self.wake.clear()
            await self.wake.wait()

        customer = self.ring.popleft()
        self.in_ring.discard(customer)
        key = self.ready_keys[customer].popleft()
        self.ready.discard(key)
        lane = self.lanes[key]
        event = lane.popleft()

        if not lane:
            del self.lanes[key]

        self.busy.add(key)
        self.inflight[event.customer] += 1
        self._offer(customer)

        return event

    def finish(self, event: Event) -> None:
        """Delivered or dead: free the key for the next event."""
        self.inflight[event.customer] -= 1
        key = self.key_of(event)
        self.busy.discard(key)
        self._mark_ready(key, event.customer)

    def back_off(self, event: Event, delay: float) -> None:
        """Free the worker now; the key stays busy until the retry."""
        self.inflight[event.customer] -= 1
        self._offer(event.customer)
        asyncio.get_running_loop().call_later(delay, self._retry, event)

    def _retry(self, event: Event) -> None:
        key = self.key_of(event)
        self.busy.discard(key)
        self.add(event, front=True)


async def fair_worker(sched: FairScheduler, session: aiohttp.ClientSession,
                      stats: Stats, rng: random.Random) -> None:
    """Take from the scheduler; hand failures back to it."""
    while True:
        event = await sched.take()

        if await post(session, event, stats):
            stats.delivered(event)
            sched.finish(event)
            continue

        delay = backoff_for(event, rng)

        if delay is None:
            stats.dead_letter(event)
            sched.finish(event)
        else:
            sched.back_off(event, delay)


def own_key(event: Event) -> Hashable:
    """Every event is its own key: nothing waits for anything."""
    return ("event", event.event_id)


def order_key(event: Event) -> Hashable:
    """One event at a time per order of a customer."""
    return (event.customer, event.order_id)


def customer_key(event: Event) -> Hashable:
    """One event at a time per customer."""
    return event.customer


KEYS: dict[str, Callable[[Event], Hashable]] = {
    "capped": own_key,
    "per-order": order_key,
    "per-customer": customer_key,
}


# ---- the run -------------------------------------------------------------

async def feed(schedule: list[Event], put: Callable[[Event], None],
               stats: Stats) -> None:
    """Release each event at its scheduled time."""
    for event in schedule:
        wait = event.created - stats.now()

        if wait > 0:
            await asyncio.sleep(wait)

        put(event)


async def sample(stats: Stats) -> None:
    """Twice a second while the feed runs: workers busy, and on slow ones."""
    while stats.now() < 60:
        stats.busy_samples.append(
            (sum(stats.busy[c] for c in SLOW_SET), sum(stats.busy.values())))
        await asyncio.sleep(0.5)


def pct(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)

    return ordered[min(len(ordered) - 1, int(p / 100 * len(ordered)))]


def report(mode: str, args: argparse.Namespace, schedule: list[Event],
           stats: Stats, fleet: dict, elapsed: float) -> None:
    """Print the numbers the article quotes."""
    totals: dict[str, int] = defaultdict(int)

    for event in schedule:
        totals[group_of(event.customer)] += 1

    print(f"mode {mode}: {len(schedule):,} events, {WORKERS} workers"
          + (f", cap {args.cap}/customer" if mode != "shared" else "")
          + f", slow customers {args.slow}")
    print(f"  attempts {stats.attempts:,}, finished in {elapsed:.0f} s"
          f" (feed 60 s, drain limit {DRAIN_LIMIT:.0f} s)")
    slow_busy = [s for s, _ in stats.busy_samples]
    all_busy = [b for _, b in stats.busy_samples]
    print(f"  workers busy: mean {sum(all_busy) / len(all_busy):.1f},"
          f" on slow customer mean {sum(slow_busy) / len(slow_busy):.1f},"
          f" max {max(slow_busy)}")

    for group in ("healthy", "big", "flaky", "slow"):
        rows = stats.latency.get(group, [])
        lat = [x for _, x in rows]
        cust = {SLOW: "0", FLAKY: "1", BIG: "2"}.get(
            {"slow": SLOW, "flaky": FLAKY, "big": BIG}.get(group, -1),
            "3-199")
        line = (f"  {group:8s} (customer {cust:5s}) delivered"
                f" {len(lat):6,}/{totals[group]:6,}")

        if lat:
            line += (f"  p50 {pct(lat, 50) * 1000:8.0f} ms"
                     f"  p99 {pct(lat, 99) * 1000:8.0f} ms"
                     f"  max {max(lat):6.1f} s")

        if stats.dead.get(group):
            line += f"  dead {stats.dead[group]}"

        print(line)

    healthy = stats.latency.get("healthy", [])
    windows = []

    for lo in range(0, 60, 10):
        lat = [x for t, x in healthy if lo <= t < lo + 10]
        windows.append(f"{lo:2d}-{lo + 10}s {pct(lat, 99):5.1f}" if lat
                       else f"{lo:2d}-{lo + 10}s   -  ")

    print("  healthy p99 by creation time (s): " + ", ".join(windows))
    ooo = {group_of(int(c)): 0 for c in fleet["received"]}

    for c, n in fleet["out_of_order"].items():
        ooo[group_of(int(c))] = ooo.get(group_of(int(c)), 0) + n

    dup = sum(fleet["duplicates"].values())
    print("  out of order at the receiver: "
          + ", ".join(f"{g} {ooo.get(g, 0)}"
                      for g in ("healthy", "big", "flaky", "slow"))
          + f"; duplicates {dup}")


async def run(mode: str, args: argparse.Namespace) -> None:
    """Reset the fleet, replay the schedule, drain, report."""
    schedule = make_schedule(75, 60, args.seed)
    # extra slow customers come from the healthy tail, never 1 or 2
    slow = [SLOW] + list(range(3, 2 + args.slow)) if args.slow else []
    SLOW_SET.clear()
    SLOW_SET.update(slow)
    rng = random.Random(args.seed + 1)
    timeout = aiohttp.ClientTimeout(total=TIMEOUT)
    connector = aiohttp.TCPConnector(limit=0)

    async with aiohttp.ClientSession(timeout=timeout,
                                     connector=connector) as session:
        async with session.post(f"{FLEET}/reset", json={
                "run": RUN, "slow": slow, "flaky": [FLAKY]}) as resp:
            await resp.read()

        stats = Stats(len(schedule), time.monotonic())

        if mode == "shared":
            queue: asyncio.Queue = asyncio.Queue()
            put = queue.put_nowait
            workers = [asyncio.create_task(
                shared_worker(queue, session, stats, rng))
                for _ in range(WORKERS)]
        else:
            sched = FairScheduler(args.cap, KEYS[mode])
            put = sched.add
            workers = [asyncio.create_task(
                fair_worker(sched, session, stats, rng))
                for _ in range(WORKERS)]

        sampler = asyncio.create_task(sample(stats))
        await feed(schedule, put, stats)
        deadline = stats.now() + DRAIN_LIMIT

        while stats.terminal < stats.total and stats.now() < deadline:
            await asyncio.sleep(0.2)

        elapsed = stats.now()

        for task in [*workers, sampler]:
            task.cancel()

        await asyncio.sleep(0.1)

        async with session.get(f"{FLEET}/stats") as resp:
            fleet = await resp.json()

    report(mode, args, schedule, stats, fleet, elapsed)


def main() -> None:
    """Parse the mode and run it."""
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["shared", *KEYS])
    parser.add_argument("--cap", type=int, default=CAP)
    parser.add_argument("--slow", type=int, default=1,
                        help="number of slow customers (0 = none)")
    parser.add_argument("--seed", type=int, default=13)
    args = parser.parse_args()
    asyncio.run(run(args.mode, args))


if __name__ == "__main__":
    main()
