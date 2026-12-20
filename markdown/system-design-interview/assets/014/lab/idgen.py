"""Snowflake-style 64-bit IDs: 41 bits of milliseconds, 10 of worker, 12 of sequence.

Three generators (naive, waiting, holding), a clock that can be stepped, and a
worker-ID lease in Postgres, with and without a ceiling.
"""
import threading
import time
import uuid

import psycopg

EPOCH_MS = 1_767_225_600_000          # 2026-01-01T00:00:00Z
MAX_SEQ = 4095                        # 12 bits
DSN = "host=127.0.0.1 port=55414 dbname=ids user=postgres password=lab"


def true_ms() -> int:
    """The machine's real clock, never stepped: used only to measure."""
    return time.time_ns() // 1_000_000 - EPOCH_MS


class StepClock:
    """The wall clock as the generator sees it, plus an offset we can step.

    I can't move the machine's real clock without moving everything else on
    it, so a step is an offset change: the same thing an NTP step looks like
    from inside the process.
    """

    def __init__(self, offset_ms: int = 0) -> None:
        self.offset_ms = offset_ms

    def now_ms(self) -> int:
        return time.time_ns() // 1_000_000 - EPOCH_MS + self.offset_ms

    def step(self, delta_ms: int) -> None:
        self.offset_ms += delta_ms


def pack(ms: int, worker: int, seq: int) -> int:
    return ms << 22 | worker << 12 | seq


def unpack_ms(snowflake: int) -> int:
    return snowflake >> 22


class NaiveGenerator:
    """Reset the sequence whenever the millisecond changes, in either direction."""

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


class WaitingGenerator(NaiveGenerator):
    """Refuse to issue while the clock is behind the last ID: wait it out."""

    def next_id(self) -> int:
        now = self.clock.now_ms()

        if now < self.last_ms:
            time.sleep((self.last_ms - now) / 1000)

            while now < self.last_ms:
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


class LeaseLost(Exception):
    pass


class LeasedGenerator(HoldingGenerator):
    """A holding generator that only issues while it holds its lease.

    With use_ceiling, it starts above the previous holder's ceiling and never
    issues a millisecond at or above its own.
    """

    def __init__(self, worker: int, clock: StepClock, floor_ms: int,
                 ceiling_ms: int, use_ceiling: bool) -> None:
        super().__init__(worker, clock)
        self.use_ceiling = use_ceiling
        self.ceiling_ms = ceiling_ms
        self.lost = False

        if use_ceiling:
            self.last_ms = floor_ms
            self.seq = -1

    def next_id(self) -> int:
        while True:
            if self.lost:
                raise LeaseLost(self.worker)

            if not self.use_ceiling:
                return super().next_id()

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

RELEASE_PLAIN = """
UPDATE worker_leases SET owner = NULL, expires_at = '-infinity'
WHERE worker_id = %(worker)s AND owner = %(owner)s
"""

RELEASE_CEILING = """
UPDATE worker_leases
SET owner = NULL, expires_at = '-infinity', ceiling_ms = %(next_ms)s
WHERE worker_id = %(worker)s AND owner = %(owner)s
"""


class WorkerLease:
    """Lease a worker ID from Postgres; renew it in a background thread."""

    def __init__(self, clock: StepClock, use_ceiling: bool, ttl_s: float = 10,
                 renew_s: float = 2, headroom_ms: int = 5000) -> None:
        self.clock = clock
        self.use_ceiling = use_ceiling
        self.ttl_s = ttl_s
        self.renew_s = renew_s
        self.headroom_ms = headroom_ms
        self.owner = uuid.uuid4()
        self.conn = psycopg.connect(DSN, autocommit=True)
        self.gen: LeasedGenerator | None = None
        self.renew_ms: list[float] = []
        self._stop = threading.Event()

    def acquire(self, poll_s: float = 0.05) -> LeasedGenerator:
        params = {"owner": self.owner, "ttl": self.ttl_s,
                  "now_ms": self.clock.now_ms(), "headroom": self.headroom_ms}

        while True:
            row = self.conn.execute(ACQUIRE, params).fetchone()

            if row:
                break

            time.sleep(poll_s)
            params["now_ms"] = self.clock.now_ms()

        worker, floor_ms, ceiling_ms = row
        self.gen = LeasedGenerator(worker, self.clock, floor_ms, ceiling_ms,
                                   self.use_ceiling)
        threading.Thread(target=self._renew_loop, daemon=True).start()

        return self.gen

    def _renew_loop(self) -> None:
        while not self._stop.wait(self.renew_s):
            started = time.perf_counter()
            row = self.conn.execute(RENEW, {
                "ttl": self.ttl_s, "now_ms": self.clock.now_ms(),
                "headroom": self.headroom_ms, "worker": self.gen.worker,
                "owner": self.owner}).fetchone()
            self.renew_ms.append((time.perf_counter() - started) * 1000)

            if row is None:
                self.gen.lost = True
                return

            self.gen.ceiling_ms = row[0]

    def release(self) -> None:
        """Graceful shutdown: give the worker ID back straight away."""
        self._stop.set()
        self.gen.lost = True
        params = {"worker": self.gen.worker, "owner": self.owner,
                  "next_ms": self.gen.last_ms + 1}
        sql = RELEASE_CEILING if self.use_ceiling else RELEASE_PLAIN
        self.conn.execute(sql, params)
