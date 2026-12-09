# Build a Python Process Pool With Two Queues, Then Find the Race in It

#### A jobs queue, a results queue and a loop make a working pool in thirty lines. Then it hangs one deploy in twelve, and later on every large batch. Here is where the parent waits at the wrong moment

**By Tihomir Manushev**

*Dec 9, 2026 · 11 min read*

---

A nightly job compresses log segments before they go to cold storage. It's CPU-bound, so someone writes a small process pool: put the segments on a jobs queue, start four workers, read the compressed bytes from a results queue. It passes every test. Then about one night in twelve, the job never finishes. Nothing crashes and nothing is logged, and every segment was archived. One worker process just sits there and the parent waits for it forever.

Someone fixes it, and the fix passes the tests too. A month later, the segments grow and the job hangs every single night.

Both bugs are about *when* the parent stops waiting. This article builds the pool with `multiprocessing.SimpleQueue`, reproduces each hang and measures how often it happens, fixes the pool properly, including a worker that dies without warning, and then finds every one of those fixes inside `ProcessPoolExecutor`. Everything ran on Python 3.12.3 on Linux, and again on 3.14.

---

### A Process Pool Is Two Queues and a Loop

The first version is the one most people write. The parent fills the jobs queue, and each worker takes jobs until the queue is empty:

```python
import multiprocessing as mp
import zlib
from collections import Counter
from multiprocessing.queues import SimpleQueue

WORKERS = 4

type Job = tuple[str, int]


def fake_segment(name: str, lines: int) -> bytes:
    """Build a log segment with the given number of request lines."""
    rows = [f"{name} 10:{i % 60:02d}:00 GET /parcels/{i * 7919 % 99991} 200"
            for i in range(lines)]

    return "\n".join(rows).encode()


def archive(jobs: SimpleQueue, results: SimpleQueue) -> None:
    """Compress segments until the job queue looks empty."""
    while not jobs.empty():
        name, lines = jobs.get()
        results.put((name, zlib.compress(fake_segment(name, lines))))


def run_pool(segments: list[Job]) -> int:
    """Archive every segment and return how many workers never exit."""
    jobs: SimpleQueue = mp.SimpleQueue()
    results: SimpleQueue = mp.SimpleQueue()

    for segment in segments:
        jobs.put(segment)

    workers = [mp.Process(target=archive, args=(jobs, results))
               for _ in range(WORKERS)]

    for worker in workers:
        worker.start()

    packed = dict(results.get() for _ in segments)
    assert len(packed) == len(segments)

    for worker in workers:
        worker.join(timeout=1)

    stuck = [worker for worker in workers if worker.is_alive()]

    for worker in stuck:
        worker.kill()

    return len(stuck)


if __name__ == "__main__":
    segments = [(f"seg-{n:02d}", 300) for n in range(12)]
    outcomes = Counter(run_pool(segments) for _ in range(200))
    print(sorted(outcomes.items()))
```

`fake_segment` stands in for reading a 300-line log file. The parent reads one result per segment, keyed by name, because results arrive in whatever order the workers finish, then joins the workers. The real job called `join()` with no timeout. This copy waits one second, kills anything still alive and counts it, so it can run the pool 200 times.

On Python 3.12.3, two runs of the script printed:

```text
[(0, 183), (1, 16), (2, 1)]
[(0, 187), (1, 12), (2, 1)]
```

In 17 of the first 200 runs and 13 of the second, one or two workers never exited. On 3.14 it was 8 of 200. The `assert` never failed, so every result arrived. The pool just couldn't shut down.

---

### Check, Then Act

The bug is in `while not jobs.empty()`. Checking the queue and taking from it are two separate operations, and the other workers can run in between. Near the end of the batch, two workers can both see one job left, both pass the check, and both call `get()`. One gets the job. The other blocks, waiting for a job that will never come, and `SimpleQueue.get()` takes no timeout, so it waits forever. This pattern is called **check-then-act**, and it's a race whenever another process can change the state between the check and the action.

The window only opens at the very end of the batch, which is why the hang shows up once in a dozen runs. Shorter jobs hit it more often: with 30-line segments, 36 of 200 runs hung. A test that runs the pool once will almost always pass.

`empty()` is the wrong tool here. It describes the queue at the moment you ask, and by the time you act on the answer, it may no longer be true. The documentation for `multiprocessing.Queue.empty()` says so directly: the answer isn't reliable, because other threads and processes keep changing the queue. The fix is to stop asking. A worker should block in `get()` and stop when it receives a stop message, a **poison pill**. Send one pill per worker after the last job, and each worker takes exactly one of them.

---

### The Fix That Waits for Production Data

Here is the pool with pills. The parent sends them after the jobs, joins the workers, and only then reads the results:

```python
import fcntl
import multiprocessing as mp
import os
import zlib
from multiprocessing.queues import SimpleQueue

WORKERS = 4

type Job = tuple[str, int]


def fake_segment(name: str, lines: int) -> bytes:
    """Build a log segment with the given number of request lines."""
    rows = [f"{name} 10:{i % 60:02d}:00 GET /parcels/{i * 7919 % 99991} 200"
            for i in range(lines)]

    return "\n".join(rows).encode()


def archive(jobs: SimpleQueue, results: SimpleQueue) -> None:
    """Compress segments until a None pill arrives."""
    while (job := jobs.get()) is not None:
        name, lines = job
        results.put((name, zlib.compress(fake_segment(name, lines))))


def run_pool(segments: list[Job]) -> None:
    """Join the workers first, then read what they produced."""
    jobs: SimpleQueue = mp.SimpleQueue()
    results: SimpleQueue = mp.SimpleQueue()
    workers = [mp.Process(target=archive, args=(jobs, results))
               for _ in range(WORKERS)]

    for worker in workers:
        worker.start()

    for segment in segments:
        jobs.put(segment)

    for _ in workers:
        jobs.put(None)

    for worker in workers:
        worker.join(timeout=3)

    print("exit codes:", [worker.exitcode for worker in workers])
    packed: dict[str, bytes] = {}

    while not results.empty():
        name, data = results.get()
        packed[name] = data

    total = sum(len(data) for data in packed.values())
    print(f"read {len(packed)} of {len(segments)}, {total:,} bytes")

    for worker in workers:
        worker.kill()


if __name__ == "__main__":
    reader, _ = os.pipe()
    print("pipe capacity:", fcntl.fcntl(reader, fcntl.F_GETPIPE_SZ))

    for lines in [100, 1000, 2000]:
        print(f"--- {lines} lines per segment")
        run_pool([(f"seg-{n:02d}", lines) for n in range(12)])
```

The `join(timeout=3)` is here so the script can report what happened. The real job joined with no timeout. The output:

```text
pipe capacity: 65536
--- 100 lines per segment
exit codes: [0, 0, 0, 0]
read 12 of 12, 7,860 bytes
--- 1000 lines per segment
exit codes: [None, None, 0, 0]
read 12 of 12, 66,952 bytes
--- 2000 lines per segment
exit codes: [None, None, None, None]
read 9 of 12, 98,583 bytes
```

With 100-line segments, everything works. With 1,000 lines the results add up to 66,952 bytes, just over the pipe's 65,536, and two workers can't exit. With 2,000 lines, none of them can. An exit code of `None` means the process is still running.

A `SimpleQueue` is a pipe with a lock, and a pipe has a fixed buffer, 64 KiB by default on Linux. `put()` writes into it. When the buffer is full, `put()` blocks until someone reads. The parent won't read until the workers exit, and the workers can't exit until the parent reads. Each side waits for the other: a **deadlock**. The fix passed the tests because the test data fit into 64 KiB.

`multiprocessing.Queue` hides this better. Its `put()` hands the item to a background feeder thread and returns at once. When I switched the results queue to `Queue` and printed a line at the end of `archive`, all four workers printed it, and all four exit codes were still `None`: before a process exits, it waits for its feeder thread to push everything into the pipe. The documentation covers this under "Joining processes that use queues": join a process only after you've read everything it put on the queue.

The last line shows a second bug in the cleanup code. After the timeout, the parent read until `empty()` returned `True` and got 9 of the 12 results. The blocked workers resumed writing as soon as it started reading, and at one instant the pipe happened to be empty. The count changes from run to run, because `empty()` is a snapshot, not a promise.

---

### Drain First, Count Finishers, Then Join

The right order is to read until every worker has said it's done, and only then join. Since results arrive in any order, each worker sends a `done` message after its last result, and the parent counts those, not the results. Counting results would hang as soon as one job failed and produced no result. This version also handles the two ways a job can fail:

```python
import multiprocessing as mp
import os
import queue
import signal
import zlib
from multiprocessing.process import BaseProcess
from multiprocessing.queues import Queue, SimpleQueue

WORKERS = 4

type Job = tuple[str, int]
type Message = tuple[str, str, bytes | str]


def fake_segment(name: str, lines: int) -> bytes:
    """Build a log segment with the given number of request lines."""
    if lines < 0:
        raise ValueError(f"corrupt header: {lines} lines")

    rows = [f"{name} 10:{i % 60:02d}:00 GET /parcels/{i * 7919 % 99991} 200"
            for i in range(lines)]

    return "\n".join(rows).encode()


def archive(jobs: SimpleQueue, results: Queue, doomed: str) -> None:
    """Compress segments until the pill, then report this worker done."""
    while (job := jobs.get()) is not None:
        name, lines = job

        if name == doomed:
            os.kill(os.getpid(), signal.SIGKILL)  # stand-in for the OOM killer

        try:
            data = zlib.compress(fake_segment(name, lines))
        except Exception as exc:
            results.put(("failed", name, repr(exc)))
        else:
            results.put(("packed", name, data))

    results.put(("done", str(os.getpid()), ""))


def check_alive(workers: list[BaseProcess]) -> None:
    """Raise if any worker exited without saying goodbye."""
    for worker in workers:
        if worker.exitcode not in (None, 0):
            for other in workers:
                other.kill()

            raise RuntimeError(
                f"worker {worker.pid} died with exit code {worker.exitcode}")


def run_pool(segments: list[Job], doomed: str = "") -> dict[str, bytes]:
    """Drain results until every worker reports done, then join."""
    jobs: SimpleQueue = mp.SimpleQueue()
    results: Queue = mp.Queue()
    workers = [mp.Process(target=archive, args=(jobs, results, doomed))
               for _ in range(WORKERS)]

    for worker in workers:
        worker.start()

    for segment in segments:
        jobs.put(segment)

    for _ in workers:
        jobs.put(None)

    packed: dict[str, bytes] = {}
    finished = 0

    while finished < WORKERS:
        try:
            message: Message = results.get(timeout=0.5)
        except queue.Empty:
            check_alive(workers)
            continue

        match message:
            case ("packed", name, bytes(data)):
                packed[name] = data
            case ("failed", name, reason):
                print(f"{name} failed: {reason}")
            case ("done", _, _):
                finished += 1

    for worker in workers:
        worker.join()

    return packed


if __name__ == "__main__":
    segments = [(f"seg-{n:02d}", 2000) for n in range(12)]
    segments.append(("seg-12", -1))
    packed = run_pool(segments)
    print(len(packed), f"{sum(map(len, packed.values())):,} bytes")

    try:
        run_pool(segments, doomed="seg-05")
    except RuntimeError as exc:
        print(exc)
```

Every message is a tagged tuple, and `match` dispatches on the tag. The parent stops after `WORKERS` `done` messages, and by then the results queue is fully drained, so `join()` returns at once, whatever the size of the data. A segment with a corrupt header raises `ValueError` inside the worker. The worker catches it and reports a `failed` message, so one bad job doesn't take the whole worker down. The results queue is a `multiprocessing.Queue` now, because `SimpleQueue.get()` has no timeout, and the timeout is what lets the parent notice a dead worker.

A dead worker is the last way the parent can wait forever. If the kernel's OOM killer ends a worker in the middle of a job, it never sends its `done`, and the counting loop waits for a message that will never arrive. The doomed segment simulates that with `SIGKILL`. Whenever the results queue is quiet for half a second, `check_alive` looks for a worker that exited with a non-zero code, kills the rest, and raises:

```text
seg-12 failed: ValueError('corrupt header: -1 lines')
12 131,440 bytes
seg-12 failed: ValueError('corrupt header: -1 lines')
worker 1871090 died with exit code -9
```

The first run archives all 12 good segments, 131,440 bytes, well over the pipe's capacity, and reports the corrupt one. The second run raises instead of hanging. Exit code `-9` means the process was killed by signal 9.

Notice that the pool raises rather than retrying. It doesn't know which job the dead worker was holding, and the documentation warns that killing a process while it uses a queue is likely to corrupt the queue's data, so other processes may get errors from it later. After a hard crash, the honest answer is that the whole pool is broken.

---

### What ProcessPoolExecutor Does for You

That's the same answer the standard library gives. Here is the same job with `ProcessPoolExecutor`, with the same corrupt segment and the same doomed one:

```python
import os
import signal
import zlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool

WORKERS = 4

type Job = tuple[str, int]


def fake_segment(name: str, lines: int) -> bytes:
    """Build a log segment with the given number of request lines."""
    if lines < 0:
        raise ValueError(f"corrupt header: {lines} lines")

    rows = [f"{name} 10:{i % 60:02d}:00 GET /parcels/{i * 7919 % 99991} 200"
            for i in range(lines)]

    return "\n".join(rows).encode()


def pack(name: str, lines: int, doomed: str) -> bytes:
    """Compress one segment; the doomed one kills its own process."""
    if name == doomed:
        os.kill(os.getpid(), signal.SIGKILL)

    return zlib.compress(fake_segment(name, lines))


def run_pool(segments: list[Job], doomed: str = "") -> dict[str, bytes]:
    """Archive every segment with ProcessPoolExecutor."""
    packed: dict[str, bytes] = {}

    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(pack, name, lines, doomed): name
                   for name, lines in segments}

        for future in as_completed(futures):
            name = futures[future]

            try:
                packed[name] = future.result()
            except ValueError as exc:
                print(f"{name} failed: {exc!r}")

    return packed


if __name__ == "__main__":
    segments = [(f"seg-{n:02d}", 2000) for n in range(12)]
    segments.append(("seg-12", -1))
    packed = run_pool(segments)
    print(len(packed), f"{sum(map(len, packed.values())):,} bytes")

    try:
        run_pool(segments, doomed="seg-05")
    except BrokenProcessPool as exc:
        print(type(exc).__name__, exc)
```

It printed:

```text
seg-12 failed: ValueError('corrupt header: -1 lines')
12 131,440 bytes
BrokenProcessPool A process in the process pool was terminated abruptly while the future was running or pending.
```

There are no queues, pills or exit codes here, but they're all inside the executor. In CPython's `concurrent/futures/process.py`, a manager thread in the parent reads results as they arrive, so a full pipe never deadlocks the workers. Shutdown sends one `None` per worker, which is safe because every real job is wrapped in a call object. The manager waits with `multiprocessing.connection.wait` on the results pipe and on every worker's process sentinel together, so a dead worker wakes it up immediately, without polling. Then it fails every pending future with `BrokenProcessPool`, just like `check_alive` gave up. A normal exception travels back to the parent and `future.result()` raises it again, with the worker's traceback attached as its cause.

One more detail is easy to miss. The executor's call queue holds only `max_workers + 1` items and is refilled as jobs finish, so most jobs wait in the parent rather than in the pipe. A job that hasn't reached the queue can still be cancelled with `future.cancel()`, and that's the reason a comment in the source gives for keeping the queue short.

---

### When a Hand-Built Pool Still Makes Sense

The executor is the right default for a batch of independent jobs. Hand-build a pool when the protocol is the point: workers that stream many messages per job or report progress. If you do, take these rules from the bugs above:

- **Never act on `empty()`, `qsize()` or `full()`.** Block on `get()` and stop on a pill, one per worker.
- **Drain, then join.** Count `done` messages, never results, and call `join()` only after the last one.
- **Turn every exception in a job into a message.** A worker that dies on a bad input takes its `done` message with it.
- **Plan for the worker that dies anyway.** Time out your reads and check exit codes, or wait on process sentinels with `connection.wait`.
- **Test with production-sized data, many times.** One of these bugs needed 64 KiB of results to appear, the other needed about a dozen runs.

---

### Conclusion

A process pool really is two queues and a loop, and every hang in this article came from the parent deciding to stop waiting at the wrong moment. Checking `empty()` before `get()` left a worker blocked on a job that another worker had already taken. Joining before draining deadlocked as soon as the results outgrew a 64 KiB pipe. Counting on every worker to say goodbye hung when the OOM killer got there first.

`ProcessPoolExecutor` exists because each of these fixes takes care to get right. Use it by default. When you need your own pool, build it in this order: pills, drain, count, join, and a plan for the dead. Then run it 200 times with real data before you trust it.
