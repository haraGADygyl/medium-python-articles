"""One order, three events, one failed attempt: the order the receiver sees.

    python3 scene.py capped       per-customer lanes, events go in parallel
    python3 scene.py per-order    one event at a time per order

Runs its own endpoint on port 58614, so it never touches fleet.py. The
endpoint answers 500 to the first attempt of order.created and 200 to
everything else, after 40 ms.
"""
import asyncio
import random
import sys
import time

import aiohttp
from aiohttp import web

import deliver

PORT = 58614
NAMES = {1: "order.created", 2: "order.paid", 3: "order.shipped"}
T0 = time.monotonic()


def stamp() -> str:
    """Milliseconds since the scene started."""
    return f"{(time.monotonic() - T0) * 1000:8.1f} ms"


async def endpoint(request: web.Request) -> web.Response:
    """The customer: fail order.created once, accept the rest."""
    body = await request.json()
    await asyncio.sleep(0.040)
    seq = body["seq"]
    first = seq not in endpoint.tried
    endpoint.tried.add(seq)
    status = 500 if seq == 1 and first else 200
    print(f"{stamp()}  customer  {NAMES[seq]:13s} -> {status}")

    return web.Response(status=status)


endpoint.tried = set()


async def main(mode: str) -> None:
    """Three events of order 4471, released 300 ms and 600 ms apart."""
    app = web.Application()
    app.add_routes([web.post("/hook/{customer}", endpoint)])
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", PORT).start()
    deliver.FLEET = f"http://127.0.0.1:{PORT}"
    events = [deliver.Event(i, deliver.FLAKY, 4471, seq, at)
              for i, (seq, at) in enumerate([(1, 0.0), (2, 0.3), (3, 0.9)])]
    stats = deliver.Stats(len(events), T0)
    sched = deliver.FairScheduler(deliver.CAP, deliver.KEYS[mode])
    rng = random.Random(4)
    timeout = aiohttp.ClientTimeout(total=deliver.TIMEOUT)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        workers = [asyncio.create_task(
            deliver.fair_worker(sched, session, stats, rng))
            for _ in range(deliver.WORKERS)]

        for event in events:
            await asyncio.sleep(max(0.0, event.created - stats.now()))
            print(f"{stamp()}  queue     {NAMES[event.seq]}")
            sched.add(event)

        while stats.terminal < len(events):
            await asyncio.sleep(0.01)

        for task in workers:
            task.cancel()

    print(f"scene {mode}: received "
          + ", ".join(NAMES[e.seq] for e in sorted(
              events, key=lambda e: e.created + stats_latency(stats, e))))
    await runner.cleanup()


def stats_latency(stats: deliver.Stats, event: deliver.Event) -> float:
    """Latency recorded for this event (scenes deliver every event)."""
    rows = stats.latency[deliver.group_of(event.customer)]

    return next(lat for created, lat in rows if created == event.created)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
