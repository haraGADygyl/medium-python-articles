# Your Python Thread Pool Scales on Some CPU Work: Which Calls Release the GIL

#### Six threads hashed a 1 MiB log segment 5.3 times faster than one. Fed in 2 KiB pieces, the same bytes ran at a third of the speed. Where the line is, and why crossing it hurts

**By Tihomir Manushev**

*Dec 19, 2026 · 11 min read*

---

A backup agent checksums and compresses log segments before it ships them off the machine. That's CPU work, and the usual advice is clear: the GIL lets only one thread run Python at a time, so use processes. Someone tries a `ThreadPoolExecutor` anyway. On six cores with six threads, SHA-256 over 1 MiB segments runs 5.3 times faster than on one thread, and `zlib.compress` 5.2 times. Serializing the same rows with `json.dumps` gets no faster at all.

Then the agent changes to hash data in 2 KiB pieces as it arrives. Same bytes, same function, same six threads, and the pool now runs at a third of the speed of a single thread. Make the pieces one byte smaller and the slowdown is gone.

"Python threads can't do CPU work" is wrong in both directions. Some C functions let go of the GIL while they work, and those scale across cores. But letting go has a price, and when a call does too little work, the price wins. Below, I measure which standard library and NumPy calls scale on a thread pool and find the exact sizes where that flips. Every run used Python 3.12.3 on an AMD Ryzen 5 3600 (six cores, twelve hardware threads), with OpenSSL 3.0.13 and NumPy 1.26.4.

---

### Eight Calls, One Thread Pool

The test, `scaling.py`, builds a synthetic log segment of about 1 MiB from a cold-storage warehouse, then runs eight workloads on it. Each one goes through pools of 1, 2, 4, 6 and 12 threads:

```python
import bz2
import hashlib
import json
import random
import re
import time
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

rng = random.Random(1987)
SEGMENT = "".join(
    f"{rng.randrange(10**6):06d} dock-{rng.randrange(40):02d} "
    f"pallet={rng.random():.5f} temp={rng.uniform(-30, 8):.2f}\n"
    for _ in range(24_000)
).encode()
COLD_PALLET = re.compile(rb"dock-(\d\d) pallet=0\.9")


def parse(segment: bytes) -> list[dict[str, object]]:
    """Turn each log line into a dict, in pure Python."""
    rows = []

    for line in segment.splitlines():
        stamp, dock, pallet, temp = line.decode().split()
        rows.append({"stamp": int(stamp), "dock": dock,
                     "pallet": float(pallet[7:]), "temp": float(temp[5:])})

    return rows


ROWS = parse(SEGMENT)
TEMPS = [row["temp"] for row in ROWS]


def hash_by_line(segment: bytes) -> bytes:
    """Feed the hash one log line at a time."""
    state = hashlib.sha256()

    for line in segment.splitlines(keepends=True):
        state.update(line)

    return state.digest()


WORKLOADS: dict[str, Callable[[], object]] = {
    "parse lines (pure Python)": lambda: parse(SEGMENT),
    "json.dumps": lambda: json.dumps(ROWS),
    "re.findall": lambda: COLD_PALLET.findall(SEGMENT),
    "sorted": lambda: sorted(TEMPS),
    "sha256, whole segment": lambda: hashlib.sha256(SEGMENT).digest(),
    "sha256, line by line": lambda: hash_by_line(SEGMENT),
    "zlib.compress": lambda: zlib.compress(SEGMENT),
    "bz2.compress": lambda: bz2.compress(SEGMENT),
}


def calls_per_second(work: Callable[[], object], threads: int,
                     calls: int) -> float:
    """Run `calls` calls on a pool and return the best rate of five."""
    best = 0.0

    with ThreadPoolExecutor(threads) as pool:
        for _ in range(5):
            start = time.perf_counter()
            list(pool.map(lambda _: work(), range(calls)))
            best = max(best, calls / (time.perf_counter() - start))

    return best


if __name__ == "__main__":
    print(f"segment: {len(SEGMENT):,} bytes")
    print(f"{'workload':27} {'1 thread':>9}"
          + "".join(f"{n:>6}" for n in ("2 th", "4 th", "6 th", "12 th")))

    for name, work in WORKLOADS.items():
        start = time.perf_counter()
        work()
        calls = max(24, round(0.5 / (time.perf_counter() - start)))
        base = calls_per_second(work, 1, calls)
        gains = [calls_per_second(work, n, calls) / base for n in (2, 4, 6, 12)]
        print(f"{name:27} {1000 / base:6.1f} ms"
              + "".join(f" {gain:4.1f}x" for gain in gains))
```

It sizes each run to about half a second on one thread and keeps the best of five. Each column is that pool's throughput divided by one thread's:

```text
$ python scaling.py
segment: 991,603 bytes
workload                     1 thread  2 th  4 th  6 th 12 th
parse lines (pure Python)     27.5 ms  0.9x  1.0x  1.0x  1.0x
json.dumps                    22.9 ms  1.0x  1.0x  1.0x  1.0x
re.findall                     1.4 ms  0.9x  0.9x  0.9x  0.9x
sorted                         2.8 ms  1.0x  0.9x  0.9x  0.9x
sha256, whole segment          0.5 ms  1.8x  3.7x  5.3x  8.0x
sha256, line by line           2.2 ms  0.9x  0.9x  0.9x  0.9x
zlib.compress                 29.3 ms  2.0x  3.7x  5.2x  6.9x
bz2.compress                  60.0 ms  2.0x  3.7x  4.8x  6.6x
```

The table splits in two, with nothing in between. The top four rows never get faster than one thread. Plain Python is no surprise, but `json.dumps`, the regex engine and `sorted` are all written in C. Being written in C doesn't help on its own.

The bottom rows scale almost linearly up to the six physical cores, except one: "sha256, line by line" calls the same C hash function as the row above it and runs at 0.9x.

---

### What It Takes to Let Go of the Lock

A C function gives up the GIL by wrapping part of its body in two macros, `Py_BEGIN_ALLOW_THREADS` and `Py_END_ALLOW_THREADS`. Between them, the thread doesn't hold the lock, so it may not touch any Python object: no reference counts, no attribute lookups, no new objects, no exceptions. Other threads are running Python in the meantime, and any object could change or disappear under it.

That rule explains the top half of the table. `json.dumps` walks dicts, floats and strings, so it touches Python objects at every step. `sorted` compares Python float objects. In the 3.12 sources, neither the `_sre` regex engine nor the `_json` accelerator uses the macro at all.

Hashing and compression are different, because they work on raw bytes. Through the **buffer protocol**, a function gets a pointer to the memory behind a `bytes`, `bytearray`, `memoryview`, `array.array` or `mmap`. The export also pins that memory: a `bytearray` can't be resized while a C function holds a view of it, and the attempt raises `BufferError`. The *contents* can still be changed by another thread, so don't do that. With the pointer in hand, OpenSSL, zlib or libbz2 can run without asking the interpreter for anything.

So look for a C function that takes a bytes-like object, does a lot of work on it, and returns a small result: hashes, checksums, compressors, and file and socket I/O.

Not every such function releases on every call, though. In CPython 3.12, `hashlib` releases the GIL only when the data passed in one call is at least 2,048 bytes, a constant called `HASHLIB_GIL_MINSIZE`. `zlib.crc32` and `zlib.adler32` release only above 5,120 bytes. `zlib.compress` releases around every call into zlib, whatever the size. A comment next to the checksum threshold gives the reason for both: releasing the GIL for very small buffers is inefficient. The "line by line" row hashes lines of about 40 bytes, so it never crosses the line and never scales.

---

### The 2,048-Byte Cliff

To find what happens on the other side of the threshold, `chunks.py` hashes 4 MiB per job, calling `update()` once per chunk of a given size. It runs 48 jobs on one thread and on six, and for the six-thread run it also counts **voluntary context switches**, the times a thread went to sleep and asked the kernel to wake it later:

```python
import hashlib
import resource
import sys
import time
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

BACKUP = bytes(range(256)) * 16_384  # 4 MiB per job
MIB = 2**20


def sha256_in_chunks(size: int) -> None:
    """Hash the backup by calling update() once per chunk."""
    state = hashlib.sha256()
    view = memoryview(BACKUP)

    for start in range(0, len(view), size):
        state.update(view[start:start + size])


def crc32_in_chunks(size: int) -> None:
    """Checksum the backup by calling zlib.crc32 once per chunk."""
    value = 0
    view = memoryview(BACKUP)

    for start in range(0, len(view), size):
        value = zlib.crc32(view[start:start + size], value)


def throughput(job: Callable[[], None], threads: int) -> tuple[float, int]:
    """Return MiB/s (best of five) and voluntary context switches."""
    best, switches = 0.0, 0
    jobs = 48

    with ThreadPoolExecutor(threads) as pool:
        for _ in range(5):
            before = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw
            start = time.perf_counter()
            list(pool.map(lambda _: job(), range(jobs)))
            elapsed = time.perf_counter() - start
            after = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw
            best = max(best, jobs * len(BACKUP) / MIB / elapsed)
            switches = after - before

    return best, switches


if __name__ == "__main__":
    chunked = {"sha256": sha256_in_chunks, "crc32": crc32_in_chunks}
    chunk_job = chunked[sys.argv[1]]
    print("chunk     1 thread    6 threads   gain  switches")

    for size in map(int, sys.argv[2:]):
        one, _ = throughput(lambda: chunk_job(size), 1)
        six, switches = throughput(lambda: chunk_job(size), 6)
        print(f"{size:>7} {one:7.0f} MiB/s {six:7.0f} MiB/s"
              f" {six / one:5.1f}x {switches:9,}")
```

Here is SHA-256 across chunk sizes:

```text
$ python chunks.py sha256 1024 2047 2048 4096 8192 16384 65536 1048576
chunk     1 thread    6 threads   gain  switches
   1024    1437 MiB/s    1426 MiB/s   1.0x       211
   2047    1560 MiB/s    1548 MiB/s   1.0x       193
   2048    1486 MiB/s     396 MiB/s   0.3x   190,597
   4096    1721 MiB/s     808 MiB/s   0.5x    88,345
   8192    1804 MiB/s    1303 MiB/s   0.7x    42,191
  16384    1811 MiB/s    4543 MiB/s   2.5x     8,071
  65536    1895 MiB/s    8557 MiB/s   4.5x       449
1048576    1915 MiB/s    9450 MiB/s   4.9x        75
```

Below 2,048 bytes, each `update()` keeps the GIL, the six threads take turns, and the pool is exactly as fast as one thread. At 2,048, `update()` starts releasing the GIL, and the pool gets three times *slower*. The context switches go from 193 to 190,597. With 48 jobs of 2,048 calls each, that is about two switches per call.

Here is why. A thread that releases the GIL signals a waiting thread to take it, and with six threads there is always one waiting. Hashing 2 KiB takes the releasing thread a little over a microsecond. Then it needs the GIL back, finds it taken, and goes to sleep until the current holder releases it and signals. A sleep and a wake-up through the kernel cost several microseconds, more than the hashing they bought. The threads spend most of their time passing the lock around.

Releasing only pays off when each release covers far more work than one handoff. It takes 16 KiB per call to beat one thread, and 64 KiB to get most of the six cores.

`zlib.crc32` has the same shape at its own threshold:

```text
$ python chunks.py crc32 5120 5121 16384 65536 1048576
chunk     1 thread    6 threads   gain  switches
   5120    3741 MiB/s    3377 MiB/s   0.9x        93
   5121    3386 MiB/s     929 MiB/s   0.3x    75,298
  16384    3989 MiB/s    2568 MiB/s   0.6x    22,498
  65536    4272 MiB/s   13313 MiB/s   3.1x     1,616
1048576    4671 MiB/s   20156 MiB/s   4.3x        51
```

CRC-32 runs more than twice as fast per byte as SHA-256 on this machine, so each call does even less work per release, and 16 KiB pieces still lose.

The single-thread column barely moves at either threshold. With nobody waiting, a release is cheap, so a one-thread benchmark can't show you this.

One more quirk in `hashlib`: the decision is made per hash object. The first `update()` of 2,048 bytes or more creates a lock for that object, and from then on *every* update releases the GIL, even a one-byte one. When I fed one object a 2 KiB header and then 1 KiB pieces, six threads ran at 0.2x.

---

### NumPy Draws the Same Line at 500 Elements

NumPy's element-wise loops release the GIL when the loop is longer than 500 elements and the data type holds no Python objects. The macro is `NPY_BEGIN_THREADS_THRESHOLDED`, in NumPy's `ndarraytypes.h`. This script takes square roots of two million elements per job, in arrays of different sizes, and then sorts the same 200,000 numbers stored two ways:

```python
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import numpy as np

rng = np.random.default_rng(2026)
ELEMENTS_PER_JOB = 2_000_000


def rate(job: Callable[[], object], threads: int) -> float:
    """Return jobs per second on a pool of `threads`, best of three."""
    best = 0.0

    with ThreadPoolExecutor(threads) as pool:
        for _ in range(3):
            start = time.perf_counter()
            list(pool.map(lambda _: job(), range(48)))
            best = max(best, 48 / (time.perf_counter() - start))

    return best


def sqrt_job(readings: np.ndarray) -> Callable[[], None]:
    """Build a job that takes square roots of 2 million elements."""
    repeats = ELEMENTS_PER_JOB // len(readings)

    def job() -> None:
        for _ in range(repeats):
            np.sqrt(readings)

    return job


if __name__ == "__main__":
    print(f"numpy {np.__version__}")

    for size in (500, 501, 5_000, 50_000, 500_000):
        job = sqrt_job(rng.random(size))
        print(f"sqrt, {size:>7,} elements: {rate(job, 6) / rate(job, 1):.1f}x")

    floats = rng.random(200_000)
    boxed = floats.astype(object)

    for label, column in (("float64", floats), ("object", boxed)):
        gain = rate(lambda: np.sort(column), 6) / rate(lambda: np.sort(column), 1)
        print(f"sort, {label:>7} array:     {gain:.1f}x")
```

```text
$ python numpy_sizes.py
numpy 1.26.4
sqrt,     500 elements: 1.0x
sqrt,     501 elements: 0.2x
sqrt,   5,000 elements: 0.8x
sqrt,  50,000 elements: 4.2x
sqrt, 500,000 elements: 4.7x
sort, float64 array:     5.3x
sort,  object array:     0.9x
```

At 500 elements the pool simply doesn't scale. At 501 it releases, and six threads run at a fifth of the speed of one. The threads beat a single one somewhere between 5,000 and 50,000 elements per call. An `object` array holds Python objects, so its sort keeps the GIL for the whole call, while the `float64` sort scales.

Matrix products have a different trap. They call BLAS, and multithreaded builds such as OpenBLAS start their own threads, so a pool of threads that each multiply matrices oversubscribes the cores. Set `OPENBLAS_NUM_THREADS=1` when you parallelize at the Python level.

---

### Make Each Release Count

The fix in every case is to give each GIL-releasing call more work. Here is the backup agent's real job, checksumming 24 log files of about 5 MB each, written two ways:

```python
import hashlib
import random
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def by_line(path: Path) -> str:
    """Hash a file the way it is often written: one line at a time."""
    state = hashlib.sha256()

    with path.open("rb") as segment:
        for line in segment:
            state.update(line)

    return state.hexdigest()


def by_block(path: Path) -> str:
    """Hash a file in 256 KiB reads with hashlib.file_digest."""
    with path.open("rb") as segment:
        return hashlib.file_digest(segment, "sha256").hexdigest()


def elapsed(checksum: Callable[[Path], str], paths: list[Path],
            threads: int) -> float:
    """Return the best of three wall times for checksumming every file."""
    best = float("inf")

    with ThreadPoolExecutor(threads) as pool:
        for _ in range(3):
            start = time.perf_counter()
            list(pool.map(checksum, paths))
            best = min(best, time.perf_counter() - start)

    return best


if __name__ == "__main__":
    rng = random.Random(42)

    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / f"segment-{n:02d}.log" for n in range(24)]

        for path in paths:
            lines = [f"{rng.randrange(10**6):06d} dock-{rng.randrange(40):02d}"
                     f" temp={rng.uniform(-30, 8):.2f}\n" for _ in range(200_000)]
            path.write_text("".join(lines))

        assert by_line(paths[0]) == by_block(paths[0])

        for checksum in (by_line, by_block):
            one, six = (elapsed(checksum, paths, n) for n in (1, 6))
            print(f"{checksum.__name__:8} 1 thread {one * 1000:5.0f} ms,"
                  f" 6 threads {six * 1000:5.0f} ms, {one / six:.1f}x")
```

```text
$ python files.py
by_line  1 thread   542 ms, 6 threads   657 ms, 0.8x
by_block 1 thread    79 ms, 6 threads    16 ms, 4.8x
```

`by_line` is the version many people write. Iterating over the file runs a Python loop, and each line is far below 2 KiB, so `update()` never releases the GIL. Six threads run slower than one. `by_block` uses `hashlib.file_digest`, added in Python 3.11, which reads into a reusable 256 KiB `bytearray` with `readinto()` and passes each block to `update()`. The reads and the hashing both release the GIL. It runs 4.8 times faster on six threads than on one, and more than thirty times faster than `by_line` on six.

Some habits follow from the measurements:

- **Hand over 64 KiB or more per call.** Collect small records in a `bytearray` and pass the whole buffer once it is big enough.
- **Slice with `memoryview`, not `bytes`.** A `bytes` slice copies the data, and the copy happens while holding the GIL.
- **Prefer one call on a whole buffer to a Python loop of calls.** The loop itself holds the GIL, whatever the calls inside do.
- **Test with your own data at your own sizes.** Or search the extension's C source for `Py_BEGIN_ALLOW_THREADS` (`NPY_BEGIN_THREADS` in NumPy) and read the condition around it.
- **Use processes for work on Python objects.** Parsing, `json`, `re` and sorting won't scale on threads in a standard build.

Python 3.13 added an optional free-threaded build without a GIL. I didn't measure it here, and most deployments still run the standard build.

---

### Conclusion

A thread pool scales on CPU work exactly when the work runs in C code that releases the GIL, and only when each release covers enough work. Hashing, compression, checksums and large NumPy arrays qualify. Anything that walks Python objects doesn't, even when it's written in C.

The thresholds that guard the release only keep it away from tiny buffers, and just above them it backfires: a 2,048-byte `update()` made the pool three times slower than a single thread, with two context switches per call. Feed the same function 64 KiB or more per call and six threads run nearly five times faster than one. Before you reach for processes, run your real calls through a thread pool at your real buffer sizes. It takes a minute, and the answer is rarely the folklore's.
