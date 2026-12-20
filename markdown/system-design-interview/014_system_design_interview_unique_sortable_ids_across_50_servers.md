# System Design Interview: Generate Unique, Sortable IDs Across 50 Servers Without a Central Database

#### A clock stepping back half a second made 9,000 duplicate IDs. Holding the clock fixed that, and then a routine deploy brought the duplicates back through the worker ID

**By Tihomir Manushev**

*Dec 20, 2026 · 11 min read*

---

A tracking team at a parcel-locker network, hiring a senior backend engineer. The interviewer is Zeynep.

The question is how fifty ingest servers can give every locker scan a unique 64-bit ID that sorts by time, with no database handing out numbers. The standard answer is a Snowflake-style ID made of a timestamp, a worker number and a counter. It stays unique only while the clock never runs backwards and no two servers share a worker number, and the generator controls neither of those.

Everything below ran on one machine: Python 3.12.3 generators at 20,000 IDs a second each, with PostgreSQL 17.6 in Docker for the worker leases and for counting duplicates, on a Ryzen 5 3600 with 32 GB.

---

### The question

**Zeynep:** Every time a parcel goes into a locker or comes out, the scanner sends an event, and fifty ingest servers write them down. Each event needs an ID that fits in a bigint and sorts roughly by time. No central sequence. How?

**Tihomir:** Snowflake-style. 41 bits of milliseconds since an epoch of our own, then 10 bits of worker number, which gives 1,024 workers, then a 12-bit counter, so 4,096 IDs per millisecond per worker. Each server gets its worker number from config and builds IDs locally.

```python
import time

EPOCH_MS = 1_767_225_600_000          # 2026-01-01T00:00:00Z
MAX_SEQ = 4095                        # 12 bits


class StepClock:
    """The wall clock as the generator sees it, plus an offset we can step."""

    def __init__(self, offset_ms: int = 0) -> None:
        self.offset_ms = offset_ms

    def now_ms(self) -> int:
        return time.time_ns() // 1_000_000 - EPOCH_MS + self.offset_ms

    def step(self, delta_ms: int) -> None:
        self.offset_ms += delta_ms


def pack(ms: int, worker: int, seq: int) -> int:
    """41 bits of milliseconds, 10 of worker, 12 of sequence."""
    return ms << 22 | worker << 12 | seq


class NaiveGenerator:
    """Reset the counter whenever the millisecond changes."""

    def __init__(self, worker: int, clock: StepClock) -> None:
        self.worker = worker
        self.clock = clock
        self.last_ms = -1
        self.seq = 0

    def next_id(self) -> int:
        now = self.clock.now_ms()

        if now == self.last_ms:
            self.seq += 1

            if self.seq > MAX_SEQ:
                while now <= self.last_ms:
                    now = self.clock.now_ms()

                self.seq = 0
        else:
            self.seq = 0

        self.last_ms = now

        return pack(now, self.worker, self.seq)


scanner_ids = NaiveGenerator(7, StepClock())

print(scanner_ids.next_id() > 0)  # True
```

**Tihomir:** The clock goes through an offset so I can step it later without touching my machine's real clock.

**Zeynep:** Does it hold up?

**Tihomir:** I ran eight generators, workers 1 to 8, at 20,000 IDs a second each for 30 seconds. Every ID went into a Postgres table with no unique key, so I could count duplicates afterwards.

```
$ python3 run.py baseline
  baseline, 8 generators x 20,000 IDs/s x 30 s: 4,799,830 IDs, 4,799,830 distinct, 0 duplicates (0 IDs issued by two processes)
```

**Tihomir:** Zero. One Python process also makes about two million IDs a second, so speed isn't what breaks this.

---

### The first trap

**Zeynep:** A server's clock has drifted half a second fast, and the time daemon steps it back. What does your generator do?

**Tihomir:** It sees a millisecond it has already used, resets the counter to zero and issues the same IDs again. I ran exactly that: the clock half a second ahead, stepped back ten seconds into the run.

```
$ python3 run.py step naive 500
  naive      worker    7  issued   599,987  longest next_id()      3.0 ms, clock behind last ID 10.00-10.00 s
  naive, clock stepped back 500 ms at t=10 s: 599,987 IDs, 590,847 distinct, 9,140 duplicates (0 IDs issued by two processes)
```

![After the step the clock reads 9,900 again, and the generator re-issues every ID it already gave out for that half second](assets/014/01-step.gif)

**Tihomir:** About 9,000 duplicates, in three runs out of three. Each one is two parcel scans with the same ID.

**Zeynep:** Half a second is a big step.

```
  naive, clock stepped back 50 ms at t=10 s: 599,973 IDs, 599,054 distinct, 919 duplicates (0 IDs issued by two processes)
  naive, clock stepped back 2000 ms at t=10 s: 599,985 IDs, 564,362 distinct, 35,623 duplicates (0 IDs issued by two processes)
```

**Tihomir:** A small step means fewer, not none. The count is close to the whole repeated stretch at 20 IDs a millisecond.

**Zeynep:** When does a clock actually go backwards?

**Tihomir:** A time daemon fixing a big offset, often at boot, or a virtual machine waking up after a pause or a move. Small corrections usually just run the clock a little slower. I haven't measured how often our machines step; I'd assume they do.

---

### Holding the clock

**Zeynep:** The usual fix is to refuse to issue until the clock catches up.

**Tihomir:** That's the waiting version. It stops the duplicates, and everything else with them.

```
$ python3 run.py step waiting 2000
  waiting    worker    7  issued   599,978  longest next_id()   1999.1 ms, clock behind last ID 10.00-10.00 s
  waiting, clock stepped back 2000 ms at t=10 s: 599,978 IDs, 599,978 distinct, 0 duplicates (0 IDs issued by two processes)
```

**Tihomir:** No duplicates, and no IDs at all for two seconds. Every scan on that server waited, and a clock that steps back a minute would stop the server for a minute.

**Zeynep:** What's the alternative?

**Tihomir:** Never let the timestamp go backwards. If the clock reads earlier than my last ID, I keep the last millisecond and keep counting. If the counter runs out, I move to the next millisecond myself.

```python
class HoldingGenerator(NaiveGenerator):
    """Never let the timestamp go backwards: hold it, keep counting."""

    def next_id(self) -> int:
        now = max(self.clock.now_ms(), self.last_ms)

        if now == self.last_ms:
            self.seq += 1

            if self.seq > MAX_SEQ:
                now += 1              # borrow the next millisecond
                self.seq = 0
        else:
            self.seq = 0

        self.last_ms = now

        return pack(now, self.worker, self.seq)
```

```
$ python3 run.py step holding 2000
  holding    worker    7  issued   599,976  longest next_id()      1.0 ms, clock behind last ID 10.00-12.01 s
  holding, clock stepped back 2000 ms at t=10 s: 599,976 IDs, 599,976 distinct, 0 duplicates (0 IDs issued by two processes)
```

**Tihomir:** Zero duplicates, and the slowest call took a millisecond. For two seconds the clock was behind the last ID, and the generator just kept counting on top of it.

![The same 2-second step: the naive generator repeats old IDs, the waiting one stops, the holding one keeps counting](assets/014/02-fixes.png)

**Zeynep:** You only get 4,096 per millisecond. Two seconds of your traffic is 40,000.

**Tihomir:** So it pushes itself forward one millisecond every 200 milliseconds or so of traffic. The timestamps are a bit off for those two seconds, but they never repeat and never go backwards.

**Zeynep:** Where does it keep the last millisecond?

**Tihomir:** In memory, and that's the hole. If the process restarts while the clock is behind, the new one has no idea what the old one issued. I restarted it half a second after a two-second step:

```
$ python3 run.py restart 2000
  before     worker    7  issued   209,987  longest next_id()      1.0 ms, clock behind last ID 10.00-10.50 s
  after      worker    7  issued   189,984  longest next_id()      2.0 ms
  holding, step back 2000 ms at t=10 s, restart at t=10.5 s: 399,971 IDs, 373,418 distinct, 26,553 duplicates (26,553 IDs issued by two processes)
```

**Tihomir:** About 27,000 duplicates, three runs out of three. Park that one, it comes back.

---

### The second trap

**Zeynep:** The worker number. Where does it come from again?

**Tihomir:** Config, in my first answer. So someone copies a config, or a second cluster comes up from the same files, and now two servers are both worker 7.

```
$ python3 run.py samecfg 20000
  two pods configured as worker 7, 20,000 IDs/s each: 1,199,961 IDs, 670,048 distinct, 529,913 duplicates (529,913 IDs issued by two processes)
$ python3 run.py samecfg 200
  two pods configured as worker 7, 200 IDs/s each: 12,055 IDs, 11,051 distinct, 1,004 duplicates (1,004 IDs issued by two processes)
```

**Tihomir:** At full rate almost every ID collided. Even at 200 a second, arriving at random, about one in six did.

**Zeynep:** Put a unique key on the table and you'd notice.

```
INSERT INTO scan_events SELECT DISTINCT ON (id) id, proc FROM issued WHERE proc = 'pod-b';
ERROR:  duplicate key value violates unique constraint "scan_events_pkey"
DETAIL:  Key (id)=(128040922599419904) already exists.
```

**Tihomir:** You'd notice by rejecting a real scan. Without the key, two parcels quietly share an ID.

**Zeynep:** Then take it from the hostname. Pod names are unique.

**Tihomir:** The names are, but there are only 1,024 slots. I simulated 100,000 deployments of 50 pods, hashing each pod name into a worker number.

```
$ python3 odds.py
crc32(pod name) % 1024   50 pods:  70.5% of 100,000 deployments have two pods on one worker ID
low 10 bits of pod IP    50 pods:  95.7% of 100,000 deployments have two pods on one worker ID
```

**Tihomir:** Seven deployments in ten had a collision: the birthday problem, fifty people and 1,024 birthdays. Pod IPs were worse in my model, because every node hands out the same small numbers.

**Zeynep:** So who hands them out?

**Tihomir:** A lease. Postgres holds a table of 1,024 rows, and a pod takes an expired row, renews it every two seconds with a ten-second expiry, and gives it back on a clean shutdown. Postgres sees one small update per pod every two seconds, never one per ID.

```python
ACQUIRE = """
WITH pick AS (
    SELECT worker_id, ceiling_ms AS floor_ms
    FROM worker_leases
    WHERE expires_at < now()
    ORDER BY worker_id
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
UPDATE worker_leases w
SET owner = %(owner)s,
    expires_at = now() + make_interval(secs => %(ttl)s),
    ceiling_ms = greatest(w.ceiling_ms, %(now_ms)s) + %(headroom)s
FROM pick
WHERE w.worker_id = pick.worker_id
RETURNING w.worker_id, pick.floor_ms, w.ceiling_ms
"""

RENEW = """
UPDATE worker_leases
SET expires_at = now() + make_interval(secs => %(ttl)s),
    ceiling_ms = greatest(ceiling_ms, %(now_ms)s + %(headroom)s)
WHERE worker_id = %(worker)s AND owner = %(owner)s
RETURNING ceiling_ms
"""
```

**Tihomir:** `SKIP LOCKED` lets two pods starting together take different rows without waiting on each other. Ignore `ceiling_ms` for now; the first version didn't have it.

---

### The handover

**Zeynep:** A deploy. Pod A shuts down cleanly and gives back worker 7, and pod B takes it a moment later on another node. B's clock is 300 milliseconds behind A's.

**Tihomir:** Then B reuses milliseconds A just used, on the same worker number. The restart hole again, across two machines.

```
$ for skew in 0 100 300 2000; do python3 run.py handover plain $skew; done
  plain lease, A releases worker 7 at t=10 s, B's clock 0 ms behind: 398,459 IDs, 398,459 distinct, 0 duplicates (0 IDs issued by two processes)
  plain lease, A releases worker 7 at t=10 s, B's clock 100 ms behind: 398,483 IDs, 397,754 distinct, 729 duplicates (729 IDs issued by two processes)
  plain lease, A releases worker 7 at t=10 s, B's clock 300 ms behind: 399,364 IDs, 394,449 distinct, 4,915 duplicates (4,915 IDs issued by two processes)
  plain lease, A releases worker 7 at t=10 s, B's clock 2000 ms behind: 398,385 IDs, 364,293 distinct, 34,092 duplicates (34,092 IDs issued by two processes)
```

![B's clock reads 9,700 after A has already issued up to 10,000 on worker 7](assets/014/03-handover.gif)

**Tihomir:** About 5,000 duplicates at 300 milliseconds, in all three runs. Any skew bigger than the gap between A's last ID and B's first one turns straight into duplicates.

**Zeynep:** I thought the lease made the number yours.

**Tihomir:** It makes it mine for a stretch of real time. But the ID doesn't carry real time, it carries whatever my clock said. Ownership has to be a range of milliseconds in the IDs themselves.

---

### Closing the window

**Tihomir:** That's the ceiling. The holder never issues a millisecond at or above it, and each renewal raises it to the holder's clock plus five seconds. On a clean release the holder lowers it to its last millisecond plus one. The next holder starts at that number and counts on it until its own clock catches up.

```python
RELEASE = """
UPDATE worker_leases
SET owner = NULL, expires_at = '-infinity', ceiling_ms = %(next_ms)s
WHERE worker_id = %(worker)s AND owner = %(owner)s
"""


class CeilingGenerator(HoldingGenerator):
    """Start above the last holder's ceiling; never reach our own."""

    def __init__(self, worker: int, clock: StepClock, floor_ms: int,
                 ceiling_ms: int) -> None:
        super().__init__(worker, clock)
        self.last_ms = floor_ms
        self.seq = -1
        self.ceiling_ms = ceiling_ms    # raised by the renewal thread

    def next_id(self) -> int:
        while True:
            now = max(self.clock.now_ms(), self.last_ms)

            if now == self.last_ms:
                seq = self.seq + 1

                if seq > MAX_SEQ:
                    now += 1
                    seq = 0
            else:
                seq = 0

            if now < self.ceiling_ms:
                self.last_ms, self.seq = now, seq

                return pack(now, self.worker, seq)

            time.sleep(0.001)          # renewals stalled: stop, don't guess
```

**Zeynep:** Same deploy, same 300 milliseconds.

```
$ python3 run.py handover ceiling 300
  pod-b      worker    7  issued   198,515  longest next_id()      0.0 ms, clock behind last ID 0.00-0.25 s
  ceiling lease, A releases worker 7 at t=10 s, B's clock 300 ms behind: 398,508 IDs, 398,508 distinct, 0 duplicates (0 IDs issued by two processes)
$ python3 run.py handover ceiling 2000
  pod-b      worker    7  issued   199,379  longest next_id()      0.3 ms, clock behind last ID 0.00-2.00 s
  ceiling lease, A releases worker 7 at t=10 s, B's clock 2000 ms behind: 399,374 IDs, 399,374 distinct, 0 duplicates (0 IDs issued by two processes)
```

![A hands the ceiling over with worker 7, and B counts on 10,001 instead of going back to 9,700](assets/014/04-ceiling.gif)

**Tihomir:** Zero in all three runs at 300 milliseconds, and zero at two seconds. B spent those two seconds counting on A's last millisecond, the same trick as the clock step.

**Zeynep:** And your parked restart?

**Tihomir:** A restart is a handover to yourself, so the same floor covers it. I didn't rerun the restart with the lease, though; the two-second handover is the closest thing I measured.

**Zeynep:** If A crashes, nobody lowers the ceiling.

**Tihomir:** Then B waits out the ten-second expiry. The ceiling was at most five seconds ahead of A's clock, so by then it's in the past and B starts on its own clock. That's from the numbers, not a run. It's also why the headroom has to stay under the expiry.

---

### What it costs

**Zeynep:** You said no central database. Now there's one.

**Tihomir:** It's off the hot path, but it's there: fifty pods renewing every two seconds is 25 small updates a second. What matters is what happens when it's gone, so I froze Postgres for 20 seconds.

```
$ python3 run.py outage
  database paused at t=10 s
  database back at t=30 s
  pod-a      worker    7  issued   799,619  longest next_id()  19033.8 ms (from t=13.03 s)
  pod-a      renewals 9, p50 9.25 ms
  ceiling lease, database paused t=10-30 s: 799,619 IDs, 799,619 distinct, 0 duplicates (0 IDs issued by two processes)
```

**Tihomir:** It ran three more seconds on its ceiling, then stopped for 19 seconds, until the first renewal after the database came back. It stops rather than guesses. More headroom rides out a longer outage, but only up to the expiry.

**Zeynep:** And per ID?

```
$ python3 run.py cost
  naive       473 ns per ID (median of 5 x 2,000,000), 2,113,422 IDs/s on one core
  holding     627 ns per ID (median of 5 x 2,000,000), 1,594,881 IDs/s on one core
  leased      622 ns per ID (median of 5 x 2,000,000), 1,608,317 IDs/s on one core
```

**Tihomir:** About 150 nanoseconds more than the naive version, and still 1.6 million IDs a second on one core. Almost all of that is the hold, not the ceiling.

**Zeynep:** Why not UUIDv7 and skip all of this?

**Tihomir:** If 128 bits fit, I'd look at it seriously: a millisecond timestamp plus 74 random bits, so no worker numbers and no lease. It doesn't fit the bigint you asked for, and it sorts only as well as the clocks agree. I haven't measured it here.

**Zeynep:** What else haven't you tested?

**Tihomir:** Fifty real servers; I ran at most eight processes on one machine. Real clock steps; I moved an offset. And how well IDs from different pods sort against each other, which depends on how closely their clocks agree.

---

### Conclusion

**Zeynep:** Sum it up for me.

**Tihomir:** Four things.

**A clock step re-issues old IDs.** Half a second back gave about 9,000 duplicates, and two seconds gave 35,623.

**Waiting out the step trades duplicates for an outage; holding the last millisecond doesn't.** Waiting stopped all IDs for 2.0 seconds, while holding kept issuing with the slowest call at 1 ms.

**A worker number from config or a hash isn't unique.** Two pods on worker 7 made 529,913 duplicates in 30 seconds, and hashing 50 pod names into 1,024 slots collided in 70.5% of deployments.

**Lease the worker number, and make the lease a range of milliseconds.** A plain lease handed to a pod 300 ms behind made about 5,000 duplicates. A ceiling made zero, for about 150 ns per ID and a hard stop when Postgres is gone longer than the headroom.

The standard answer treats the timestamp and the worker number as facts. Both are claims, one made by a clock that can be corrected and one by whoever wrote the config. An ID is unique when no (worker, millisecond) pair is ever used twice, so make that pair something the system hands over explicitly instead of something each machine reads off itself.
