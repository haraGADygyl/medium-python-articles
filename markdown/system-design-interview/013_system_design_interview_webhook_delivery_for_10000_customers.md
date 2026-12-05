# System Design Interview: Design Webhook Delivery for 10,000 Customers

#### One slow endpoint with 3% of the traffic held 43 of 50 workers and made everyone else's webhooks 90 seconds late. The fix for that broke event order, and the fix for order has a price

**By Tihomir Manushev**

*Dec 5, 2026 · 11 min read*

---

A developer-platform team at a wholesale-ordering marketplace for independent cafés, hiring a senior backend engineer. The interviewer is Lachlan.

The question is how to deliver order webhooks to thousands of customer servers. The standard answer is a queue and a pool of workers that POST each event and retry with backoff. It works until one customer's server gets slow, and then every fix trades fairness against order.

Everything below ran on one machine: Python 3.12.3 and aiohttp 3.14 for both the delivery service and a fake fleet of 200 customer endpoints, on a Ryzen 5 3600 with 32 GB.

---

### The question

**Lachlan:** Every time an order changes, we tell the supplier's own server: created, paid, shipped. About 10,000 suppliers, each with a URL. How do you deliver those?

**Tihomir:** Every event goes on a queue, and a pool of 50 workers takes the oldest one and POSTs it to that customer's URL with a 10-second timeout. Anything that isn't a 2xx comes back after 1, 2, 4, 8 and 16 seconds, with some jitter. After six attempts it goes to a dead-letter list, a pile of failures for a person to look at.

```python
import asyncio
import random
from dataclasses import dataclass

import aiohttp

HOOKS = "http://127.0.0.1:58613/hook"
BACKOFF = [1, 2, 4, 8, 16]
rng = random.Random()


@dataclass
class Event:
    """One webhook: the n-th change to an order, for one customer."""

    event_id: int
    customer: int
    order_id: int
    seq: int
    attempts: int = 0


dead_letters: list[Event] = []


async def post(session: aiohttp.ClientSession, event: Event) -> bool:
    """One delivery attempt; True on a 2xx. The session times out at 10 s."""
    event.attempts += 1
    body = {"event_id": event.event_id, "order_id": event.order_id,
            "seq": event.seq}

    try:
        async with session.post(f"{HOOKS}/{event.customer}",
                                json=body) as resp:
            return resp.status < 300
    except (TimeoutError, aiohttp.ClientError):
        return False


def backoff_for(event: Event) -> float | None:
    """Seconds before the next attempt, or None after six attempts."""
    if event.attempts > len(BACKOFF):
        return None

    return BACKOFF[event.attempts - 1] * rng.uniform(0.8, 1.2)


async def shared_worker(queue: asyncio.Queue,
                        session: aiohttp.ClientSession) -> None:
    """Take the oldest event, whoever it is for; retry by re-queueing."""
    loop = asyncio.get_running_loop()

    while True:
        event = await queue.get()

        if await post(session, event):
            continue

        delay = backoff_for(event)

        if delay is None:
            dead_letters.append(event)
        else:
            loop.call_later(delay, queue.put_nowait, event)
```

**Lachlan:** Why 50 workers?

**Tihomir:** It's well over what the load needs. I ran 300 events a second for a minute against 200 fake customers that answer in 20 to 80 milliseconds. One of them, customer 1, returns a 500 to 30% of requests.

```
mode shared: 18,184 events, 50 workers, slow customers 0
  workers busy: mean 15.0, on slow customer mean 0.0, max 0
  healthy  (customer 3-199) delivered 13,852/13,852  p50       53 ms  p99       86 ms  max    0.1 s
```

**Tihomir:** Fifteen workers busy on average, and 99% of deliveries land within 86 milliseconds of the event.

---

### The first trap

**Lachlan:** One supplier's server starts taking ten seconds to answer. What happens to everyone else?

**Tihomir:** I made customer 0 do that. It answers in 6 to 14 seconds, so about half its requests hit my timeout and get retried, and it gets 3% of the events.

```
mode shared: 18,184 events, 50 workers, slow customers 1
  workers busy: mean 49.1, on slow customer mean 42.8, max 50
  healthy  (customer 3-199) delivered 13,852/13,852  p50    43325 ms  p99    90951 ms  max   92.8 s
  healthy p99 by creation time (s):  0-10s   7.6, 10-20s  28.2, 20-30s  43.2, 30-40s  57.2, 40-50s  75.2, 50-60s  91.1
```

**Tihomir:** On average 43 of the 50 workers were waiting on that one customer. Everyone else's p99 went from 86 milliseconds to 91 seconds, and it climbed for as long as the run lasted. Three runs, 90 to 92 seconds each time.

**Lachlan:** Three percent of the traffic took the whole pool?

**Tihomir:** A healthy delivery holds a worker for about 50 milliseconds, and a slow one for about nine seconds. Customer 0 sends about ten events a second, so it wants around 90 workers by itself, before any retries. That's arithmetic, not a measurement, but the pool was full for the whole minute.

**Lachlan:** So give it 150 workers.

**Tihomir:** Then two slow customers fill it. Any pool sized for the healthy load is one slow endpoint away from full. The problem isn't the size, it's that one shared queue lets any customer take any worker.

---

### A lane per customer

**Lachlan:** So what changes?

**Tihomir:** Each customer gets its own queue, a lane, and the workers go round the lanes in turn. No customer gets more than eight requests in flight, so a slow one can only slow down its own lane.

```python
from collections import defaultdict, deque
from collections.abc import Callable, Hashable

CAP = 8


class FairScheduler:
    """Per-customer lanes served round-robin, CAP in flight per customer.

    Events that share a key go one at a time and in order: the key stays
    busy while its event is in flight or waiting out a backoff.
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


async def fair_worker(sched: FairScheduler,
                      session: aiohttp.ClientSession) -> None:
    """Take from the scheduler; hand failures back to it."""
    while True:
        event = await sched.take()

        if await post(session, event):
            sched.finish(event)
            continue

        delay = backoff_for(event)

        if delay is None:
            dead_letters.append(event)
            sched.finish(event)
        else:
            sched.back_off(event, delay)


def own_key(event: Event) -> Hashable:
    """Every event is its own key: nothing waits for anything."""
    return ("event", event.event_id)


lanes = FairScheduler(CAP, key_of=own_key)
```

**Tihomir:** The scheduler asks `key_of` which events have to wait for each other. For now every event is its own key, so none of them wait.

![With one shared queue the slow customer holds the workers; with a lane per customer only its own lane stalls](assets/013/01-lanes.gif)

**Lachlan:** Same slow customer?

```
mode capped: 18,184 events, 50 workers, cap 8/customer, slow customers 1
  workers busy: mean 22.7, on slow customer mean 7.9, max 8
  healthy  (customer 3-199) delivered 13,852/13,852  p50       51 ms  p99       81 ms  max    0.1 s
  slow     (customer 0    ) delivered     91/   628  p50    92146 ms  p99   166750 ms  max  166.7 s
```

**Tihomir:** 81 milliseconds at p99, as good as with no slow customer at all. Customer 0 holds eight workers and never more.

**Lachlan:** And customer 0 itself?

**Tihomir:** Worse off. Only 91 of its 628 events got through in three minutes, and its lane keeps growing. But its server can't take more anyway, so I'd alert them and pause the endpoint rather than let the backlog grow for days.

---

### The second trap

**Lachlan:** Customer 1 fails 30% of the time. Order 4471 is created, paid a moment later, then shipped. What does their server see?

**Tihomir:** If "created" gets a 500, its retry waits a second, and "paid" doesn't wait for it. I ran exactly that, one order on its own:

```
     1.0 ms  queue     order.created
    42.5 ms  customer  order.created -> 500
   303.9 ms  queue     order.paid
   345.7 ms  customer  order.paid    -> 200
   900.3 ms  queue     order.shipped
   941.8 ms  customer  order.shipped -> 200
   983.5 ms  customer  order.created -> 200
scene capped: received order.paid, order.shipped, order.created
```

![The failed event backs off to the end of the lane, and the later events go past it](assets/013/02-reorder.gif)

**Tihomir:** Paid, shipped, then created. Their code gets a payment for an order it has never heard of.

**Lachlan:** How often, over the full run?

```
  out of order at the receiver: healthy 314, big 71, flaky 176, slow 23; duplicates 4
```

**Tihomir:** Customer 1 got 176 to 211 of its 956 events out of order across three runs, so about one in five. Even healthy customers got 312 to 339, with no failures at all. When two events of one order are close together, two workers carry them at once, and the second can land first.

**Lachlan:** Did the lanes cause that?

**Tihomir:** No. The shared pool did the same, 319 and 189 with no slow customer. My first design never promised order. I just hadn't noticed.

---

### One order at a time

**Lachlan:** Then send one event at a time per customer.

**Tihomir:** That's one option, and it's why the scheduler has a key. Events that share a key go one at a time and in order, and the key stays busy while its event waits out a backoff. So the key decides how much order you get:

```python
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

orders = FairScheduler(CAP, KEYS["per-order"])
```

**Tihomir:** Per order is what this customer actually needs. Same scene:

```
     0.8 ms  queue     order.created
    42.7 ms  customer  order.created -> 500
   301.2 ms  queue     order.paid
   900.4 ms  queue     order.shipped
   988.7 ms  customer  order.created -> 200
  1030.7 ms  customer  order.paid    -> 200
  1072.5 ms  customer  order.shipped -> 200
scene per-order: received order.created, order.paid, order.shipped
```

![The failed event keeps its order's key busy, so paid and shipped wait behind the retry](assets/013/03-per-order.gif)

**Lachlan:** Paid waited.

**Tihomir:** About 690 milliseconds, behind the retry. Over the full run nothing arrived out of order: zero in all three runs, for every customer.

**Lachlan:** Why per order and not per customer? Simpler.

**Tihomir:** Much slower. One request in flight at about 53 milliseconds each is roughly 19 events a second at most, and customer 2 sends about 46.

```
mode per-customer: 18,184 events, 50 workers, cap 8/customer, slow customers 1
  big      (customer 2    ) delivered  2,748/ 2,748  p50    41273 ms  p99    80698 ms  max   81.3 s
  flaky    (customer 1    ) delivered    213/   956  p50   142779 ms  p99   167632 ms  max  168.5 s  dead 1
```

**Tihomir:** Customer 2's p99 went to 80 seconds. And every 500 at customer 1 stopped all of its orders, not just one, so only 213 to 275 of its 956 events got through in three minutes.

![Each ordering key buys a different guarantee at a different price](assets/013/04-choice.png)

---

### What it costs

**Lachlan:** And per order, what does that cost?

```
mode per-order: 18,184 events, 50 workers, cap 8/customer, slow customers 1
  healthy  (customer 3-199) delivered 13,852/13,852  p50       55 ms  p99      128 ms  max    0.2 s
  flaky    (customer 1    ) delivered    955/   956  p50      893 ms  p99    11990 ms  max   30.4 s  dead 1
```

**Tihomir:** Customer 1's median went from about 65 milliseconds to 0.7 to 0.9 seconds, because every failure now holds up the rest of its order. Healthy p99 went from 81 to about 126 milliseconds, since an event right behind another waits for the first answer. Nothing was lost: every healthy event was delivered.

**Lachlan:** And an event that fails six times?

**Tihomir:** It goes to the dead-letter list and the next event in the order goes out, so order breaks right there. One or two per run did that. Blocking the order until a person looks is the other choice, and I think it's worse. Either way, the payload carries the sequence number, so the receiver can spot the gap.

**Lachlan:** Six slow suppliers at once?

```
mode capped: 18,184 events, 50 workers, cap 8/customer, slow customers 6
  workers busy: mean 48.5, on slow customer mean 39.3, max 45
  healthy  (customer 3-199) delivered 13,464/13,464  p50     4851 ms  p99    29946 ms  max   37.7 s
```

**Tihomir:** Full again, and healthy p99 is 30 seconds. Six times eight is 48 of my 50 workers, so the cap protects against one bad customer, not six. I'd give slow endpoints their own small pool, or shrink a customer's cap when its latency climbs, but I haven't measured either.

**Lachlan:** What else haven't you tested?

**Tihomir:** Scale: 200 customers instead of 10,000, an in-memory queue, one process. A real system keeps the lanes in a database and runs several delivery machines, and all of one customer's events have to go through the same machine or the key means nothing. Also, in the shared run 221 to 225 of the slow customer's events arrived twice: its server finished after we'd given up, and the retry delivered it again. Receivers need the event ID to drop duplicates.

---

### Conclusion

**Lachlan:** Sum it up for me.

**Tihomir:** Four things.

**One shared queue lets one slow customer take every worker.** With 3% of the traffic it held 43 of 50 workers, and everyone else's p99 went from 86 ms to 91 seconds.

**A lane per customer with a cap keeps the damage in that lane.** Healthy p99 was back to 81 ms, and the slow customer's backlog became its own problem, until six slow customers filled the pool again.

**Retries and parallel workers both break order.** About one in five events for the failing customer arrived after a later event of the same order, and healthy customers got 312 to 339 with no failures at all.

**Pick the ordering key per endpoint.** Per order gave zero out-of-order events for about 0.7 seconds more median latency on the failing customer. Per customer allowed one request at a time, and the busiest customer's p99 hit 80 seconds.

The standard answer treats webhook delivery as one queue of work. It's really 10,000 queues sharing one set of workers. Decide how much of the pool each customer may take, then decide what has to stay in order, and give it the smallest key that keeps it there.
