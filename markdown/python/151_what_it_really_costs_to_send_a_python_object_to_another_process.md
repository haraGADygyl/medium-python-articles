# What It Really Costs to Send a Python Object to Another Process

#### Eight worker processes counted seismograph spikes slower than one plain loop. The same numbers in an array made them three times faster. Where the time goes, and when shared memory pays

**By Tihomir Manushev**

*Dec 24, 2026 · 11 min read*

---

A seismic monitoring network collects one-hour traces from 32 stations, a million samples each. A script counts the samples above a threshold, the spikes someone should look at. One plain loop takes 0.38 seconds. That's CPU-bound pure Python, so the textbook fix is a `ProcessPoolExecutor`: eight workers, eight cores, no GIL to share. The pool takes 0.44 seconds.

Nothing is broken. Each worker is a separate interpreter with its own memory, so a trace can only reach it as bytes. The parent pickles the trace, pushes it through a pipe, and the worker rebuilds every float from those bytes. For this job, the trip costs more than the counting. Put the same numbers in an `array('d')` and the pool finishes in 0.13 seconds, three times faster than the loop.

Below, I measure what a process boundary charges per object and per task, what `chunksize` does for small tasks, and when `multiprocessing.shared_memory` pays for itself. Every number comes from Python 3.14.2 on an Apple M1 Pro (eight performance cores, two efficiency cores) running macOS, where pools start workers with `spawn`. Pool timings are the median of five runs.

---

### Where the Time Goes

When you call `pool.map(spike_count, traces)`, each trace goes through four steps before any counting starts. The parent pickles it, writes the bytes to a pipe, the worker reads them, and the worker unpickles them into a new list. The result comes back the same way. Here it's a single `int`, so the return trip costs next to nothing. The first two steps happen in the parent, one task after another, while the workers wait.

You can measure the steps in one process, with no pool at all:

```python
import pickle
import random
from array import array
from collections.abc import Callable, Iterable
from time import perf_counter


def best_ms(action: Callable[[], object], rounds: int = 7) -> float:
    """Return the fastest of several timings, in milliseconds."""
    fastest = float("inf")

    for _ in range(rounds):
        started = perf_counter()
        action()
        fastest = min(fastest, perf_counter() - started)

    return fastest * 1000


def spike_count(trace: Iterable[float], limit: float = 2.5) -> int:
    """Count samples above the limit, one Python comparison each."""
    return sum(1 for sample in trace if sample > limit)


rng = random.Random(2026)
as_list = [rng.gauss(0.0, 1.0) for _ in range(1_000_000)]
as_array = array("d", as_list)

for label, trace in (("list", as_list), ("array", as_array)):
    blob = pickle.dumps(trace)
    dump_ms = best_ms(lambda: pickle.dumps(trace))
    load_ms = best_ms(lambda: pickle.loads(blob))
    work_ms = best_ms(lambda: spike_count(trace))
    print(f"{label:5} {len(blob):>9,} bytes  dumps {dump_ms:4.1f} ms  "
          f"loads {load_ms:4.1f} ms  work {work_ms:4.1f} ms")
```

`pickle.dumps` with no protocol argument uses the default, which is what `multiprocessing` uses too. The output:

```text
list  9,003,247 bytes  dumps  9.4 ms  loads 20.0 ms  work 11.8 ms
array 8,000,089 bytes  dumps  1.0 ms  loads  0.4 ms  work 19.1 ms
```

For the list, the round trip costs 29.4 ms, two and a half times the 11.8 ms of actual work. The worse part is where the 9.4 ms of `dumps` runs: in the parent. Thirty-two traces cost 0.30 seconds of pickling, one after another, before the pipe has moved a byte. The serial loop needs only 0.38 seconds for everything. That's Amdahl's law, with the serial fraction supplied by the pool itself.

---

### The Container Is the Cost

The two pickles are nearly the same size, 9.0 MB against 8.0 MB, yet the list takes 20 times longer to round-trip. Pickling cost follows the number of objects, not the number of bytes. `pickletools` shows why:

```python
import pickle
import pickletools
from array import array

pickletools.dis(pickle.dumps([0.5, -1.25, 3.0]))
pickletools.dis(pickle.dumps(array("d", [0.5, -1.25, 3.0])))
```

Trimmed to the opcodes, the two listings read:

```text
list:   EMPTY_LIST  MARK  BINFLOAT 0.5  BINFLOAT -1.25  BINFLOAT 3.0  APPENDS  STOP
array:  'array' '_array_reconstructor' STACK_GLOBAL  MARK  ... 'd'  BININT1 16
        SHORT_BINBYTES b'\x00\x00\x00\x00\x00\x00\xe0?...'  TUPLE  REDUCE  STOP
```

The list gets one `BINFLOAT` opcode per element: a `G` byte plus the eight bytes of the double, which is where nine bytes per sample comes from. Writing them means visiting a million float objects. Reading them means allocating a million new ones, which is why `loads` is the expensive half. The array pickles as a reference to a rebuild function and one block of raw bytes, so each side does a single memory copy.

Now the real pool, with a second analysis that does eight times the work on the same bytes:

```python
import random
import statistics
from array import array
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter

STATIONS = 32
SAMPLES = 1_000_000


def spike_count(trace: Iterable[float], limit: float = 2.5) -> int:
    """Count samples above the limit, one Python comparison each."""
    return sum(1 for sample in trace if sample > limit)


def eight_passes(trace: Iterable[float]) -> int:
    """Scan the same trace at eight limits: eight times the work per byte."""
    return sum(spike_count(trace, 2.0 + step / 8) for step in range(8))


def median_seconds(job: Callable[[], object], rounds: int = 5) -> float:
    """Run the job several times and return the median wall time."""
    timings = []

    for _ in range(rounds):
        started = perf_counter()
        job()
        timings.append(perf_counter() - started)

    return statistics.median(timings)


if __name__ == "__main__":
    rng = random.Random(2026)
    lists = [[rng.gauss(0.0, 1.0) for _ in range(SAMPLES)]
             for _ in range(STATIONS)]
    arrays = [array("d", trace) for trace in lists]

    with ProcessPoolExecutor(max_workers=8) as pool:
        list(pool.map(abs, range(8)))  # start the workers before timing

        for analysis in (spike_count, eight_passes):
            serial = median_seconds(lambda: list(map(analysis, lists)))
            pooled_lists = median_seconds(
                lambda: list(pool.map(analysis, lists)))
            pooled_arrays = median_seconds(
                lambda: list(pool.map(analysis, arrays)))
            print(f"{analysis.__name__:12} serial {serial:.2f} s  "
                  f"pool+lists {pooled_lists:.2f} s  "
                  f"pool+arrays {pooled_arrays:.2f} s")
```

The `if __name__ == "__main__":` guard is required under `spawn`: each worker imports the script, and without the guard it would rebuild all 32 traces and then fail with a `RuntimeError` when it tried to start a pool of its own. The warm-up call keeps process startup out of the timings.

```text
spike_count  serial 0.38 s  pool+lists 0.44 s  pool+arrays 0.13 s
eight_passes serial 3.08 s  pool+lists 0.64 s  pool+arrays 0.67 s
```

In the first row, lists make the pool lose and arrays make it win by 2.9 times. In the second row, the work per byte is eight times higher, and the pool wins 4.8 times *with lists*, because the trip now hides behind the counting. Arrays don't help there. A Python loop over an `array` runs slower than one over a list (19.1 ms against 11.8 ms above), because every item read creates a new float object, while a list hands back floats that already exist. Arrays make the trip cheap and the loop more expensive, so the bigger of the two costs decides.

So the test to run before writing any pool code is this: time `dumps` plus `loads` for one task's arguments, and time the work for one task. If the trip is a large fraction of the work, the pool will scale badly. If it's larger than the work, the pool can lose to a loop.

---

### Many Small Tasks: `chunksize`

At the other extreme, the arguments are tiny and so is the work. Now the bytes don't matter, but the messages do. Every task is a separately pickled call, a future, a trip through the executor's queues and a result message.

```python
import statistics
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter

GAIN = 0.000_25  # metres per second per count, for one made-up sensor


def to_velocity(raw_count: int) -> float:
    """Convert one raw digitizer count to ground velocity."""
    return raw_count * GAIN


def median_seconds(job: Callable[[], object], rounds: int = 5) -> float:
    """Run the job several times and return the median wall time."""
    timings = []

    for _ in range(rounds):
        started = perf_counter()
        job()
        timings.append(perf_counter() - started)

    return statistics.median(timings)


if __name__ == "__main__":
    counts = range(200_000)
    serial = median_seconds(lambda: list(map(to_velocity, counts)))

    print(f"serial          {serial:.3f} s")

    with ProcessPoolExecutor(max_workers=8) as pool:
        list(pool.map(abs, range(8)))  # start the workers before timing

        for size in (1, 100, 5_000):
            pooled = median_seconds(
                lambda: list(pool.map(to_velocity, counts, chunksize=size)))
            print(f"chunksize={size:<5} {pooled:.3f} s")
```

```text
serial          0.011 s
chunksize=1     16.739 s
chunksize=100   0.245 s
chunksize=5000  0.045 s
```

`ProcessPoolExecutor.map` defaults to `chunksize=1`, so every conversion travels on its own: 84 µs per item, for a multiplication that takes about 55 ns. Sending 100 items per message is 68 times faster, and 5,000 per message is five times faster again. Even then, the pool is four times slower than plain `map`. No batch size makes 55 ns of work worth shipping. Watch for two traps here. `ThreadPoolExecutor.map` accepts `chunksize` and ignores it, and `submit()` always sends exactly one call. If you use `submit()`, batch by passing slices yourself.

---

### Send It Once

The third shape is one large dataset that every task needs, plus a small per-task argument. Here, a single 4-million-sample trace gets scanned at 64 different limits. `pool.map(spike_count, repeat(samples), LIMITS)` ships the whole trace 64 times. There are two ways to ship less. An **initializer** runs once in each worker at startup, and its arguments are pickled once per worker: eight copies instead of 64. **Shared memory** puts one copy in a block the operating system maps into every process, and each worker receives only the block's name.

```python
import random
import statistics
from array import array
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from multiprocessing import shared_memory
from time import perf_counter

SAMPLES = 4_000_000
LIMITS = [1.0 + step / 32 for step in range(64)]
_samples: Iterable[float] = ()  # filled once per worker by an initializer
_block: shared_memory.SharedMemory | None = None


def spike_count(trace: Iterable[float], limit: float = 2.5) -> int:
    """Count samples above the limit, one Python comparison each."""
    return sum(1 for sample in trace if sample > limit)


def keep_copy(samples: Iterable[float]) -> None:
    """Initializer: hold on to the copy this worker received at startup."""
    global _samples
    _samples = samples


def attach(block_name: str) -> None:
    """Initializer: map the parent's shared block instead of copying it."""
    global _block, _samples
    _block = shared_memory.SharedMemory(name=block_name)
    _samples = _block.buf.cast("d")[:SAMPLES]


def count_kept(limit: float) -> int:
    """Count spikes in whatever the initializer left in this worker."""
    return spike_count(_samples, limit)


def median_seconds(job: Callable[[], object], rounds: int = 5) -> float:
    """Run the job several times and return the median wall time."""
    timings = []

    for _ in range(rounds):
        started = perf_counter()
        job()
        timings.append(perf_counter() - started)

    return statistics.median(timings)


def sent_per_task(samples: Iterable[float]) -> list[int]:
    """Ship the whole dataset along with every single limit."""
    with ProcessPoolExecutor(max_workers=8) as pool:
        return list(pool.map(spike_count, repeat(samples), LIMITS))


def sent_per_worker(samples: Iterable[float]) -> list[int]:
    """Ship the dataset once to each worker, then only the limits."""
    with ProcessPoolExecutor(max_workers=8, initializer=keep_copy,
                             initargs=(samples,)) as pool:
        return list(pool.map(count_kept, LIMITS))


def shared(packed: array) -> list[int]:
    """Copy the dataset into shared memory once; workers map it by name."""
    block = shared_memory.SharedMemory(create=True, size=len(packed) * 8)

    try:
        staging = block.buf.cast("d")
        staging[:len(packed)] = packed
        staging.release()

        with ProcessPoolExecutor(max_workers=8, initializer=attach,
                                 initargs=(block.name,)) as pool:
            return list(pool.map(count_kept, LIMITS))
    finally:
        block.close()
        block.unlink()


if __name__ == "__main__":
    rng = random.Random(2026)
    as_list = [rng.gauss(0.0, 1.0) for _ in range(SAMPLES)]
    as_array = array("d", as_list)
    runs = [
        ("list, per task", lambda: sent_per_task(as_list)),
        ("list, per worker", lambda: sent_per_worker(as_list)),
        ("array, per task", lambda: sent_per_task(as_array)),
        ("array, per worker", lambda: sent_per_worker(as_array)),
        ("shared memory", lambda: shared(as_array)),
        ("serial, list", lambda: [spike_count(as_list, x) for x in LIMITS]),
    ]

    for label, job in runs:
        print(f"{label:18} {median_seconds(job):.2f} s")
```

Each pool here is created inside its timed function, because an initializer only runs when a worker starts. Startup is part of the price of every row except the serial one.

```text
list, per task     3.87 s
list, per worker   1.78 s
array, per task    1.27 s
array, per worker  1.07 s
shared memory      0.91 s
serial, list       3.33 s
```

Shipping the list with every task, eight processes lose to one loop again. At the 9.4 ms per million floats measured earlier, the parent spends about 2.4 seconds just pickling. Sending it once per worker halves the total. Shared memory is fastest, 3.7 times faster than the serial loop, and the parent never pickles a sample. Memory follows the same order. The per-worker rows leave eight private copies behind: 32 MB each as an array, and about 128 MB each as a list, since every float is a 24-byte object plus an 8-byte pointer. Shared memory keeps one 32 MB block mapped into all nine processes.

---

### Shared Memory Has Sharp Edges

The `[:SAMPLES]` slice in `attach()` and the `staging.release()` call in `shared()` each guard against a real failure. My first draft had neither:

```python
from multiprocessing import shared_memory

block = shared_memory.SharedMemory(create=True, size=8_000_000)
samples = block.buf.cast("d")

print(block.size, len(samples))  # 8011776 1001472 (macOS, 16 KiB pages)

try:
    block.close()
except BufferError as error:
    print(f"BufferError: {error}")
    # BufferError: cannot close exported pointers exist

samples.release()
block.close()
block.unlink()
```

First, the block can be larger than you asked for. On macOS the size rounds up to a whole 16 KiB page, so a cast view over the full buffer has 1,472 extra doubles at the end, and assigning an 8,000,000-byte array to it raises `ValueError`. Always slice to the length you mean. Second, `close()` refuses to run while any `memoryview` of the buffer is alive, so release your views first. If an exception skips the cleanup, the resource tracker warns at exit about leaked `shared_memory` objects, because the block outlives the process. `close()` detaches one process. `unlink()` destroys the block, and only the creator should call it, exactly once.

The module also offers `ShareableList`, which looks like the friendly option and isn't a shared list:

```python
from multiprocessing import shared_memory
from time import perf_counter

channel = shared_memory.ShareableList([0.5, -1.25, "BHZ", None])

try:
    channel[2] = "BHZ-north-vertical"
except ValueError as error:
    print(f"ValueError: {error}")
    # ValueError: bytes/str item exceeds available storage

try:
    shared_memory.ShareableList([{"station": "KRV"}])
except KeyError as error:
    print(f"KeyError: {error}")  # KeyError: <class 'dict'>

readings = [0.001 * n for n in range(200_000)]
shared_readings = shared_memory.ShareableList(readings)
started = perf_counter()
sum(shared_readings)
shared_ms = (perf_counter() - started) * 1000
started = perf_counter()
sum(readings)
plain_ms = (perf_counter() - started) * 1000

print(f"{shared_ms:.0f} ms vs {plain_ms:.1f} ms")  # 154 ms vs 0.6 ms

for owner in (channel, shared_readings):
    owner.shm.close()
    owner.shm.unlink()
```

Its length is fixed, with no `append`. It holds only `int`, `float`, `bool`, `str`, `bytes` and `None`, and each string slot is sized when the list is created, so a longer string doesn't fit. Each item read decodes the value from the raw block, which made summing it about 250 times slower than summing a list. Use it for a handful of shared settings or counters, not for data you loop over.

---

### Choosing How to Send

Start with the ratio. Time `pickle.dumps` and `pickle.loads` on one task's arguments and compare that with the work. If the work isn't several times larger, fix the data before you tune the pool.

Next, pick the container. Large numeric data belongs in `array`, `bytes` or a NumPy array, all of which pickle as one block of raw bytes. Lists, dicts and dataclasses pickle element by element, with an object allocation for each element on the other side.

Send less. If every task needs the same data, use an initializer or shared memory. Even better, send a file path or a row range and let the worker load its own slice, which turns the transfer into parallel reads instead of a serial pickle in the parent.

Batch small tasks with `chunksize`, and accept that some work is too small to ship at all. Return small results, too. A worker that sends back a large list pays the same trip in the other direction, and the parent unpickles every reply alone.

---

### Conclusion

A process pool escapes the GIL by giving every worker its own memory, and it charges for that at the boundary. Every argument is pickled in the parent, one task at a time, and rebuilt in the worker object by object. For a million floats in a list, that round trip took 29 ms against 12 ms of real work, and it made eight processes slower than one loop. The same floats in an array took 1.4 ms. Tiny tasks pay per message instead: 84 µs each at the default `chunksize`.

Before you parallelize, measure one task's trip against its work. Then shrink the trip: a flat container, a larger chunk, an initializer, or a shared block that no one has to copy.
