# The Python Sentinel That Did Not Survive the Trip Between Processes

#### `object()` is the textbook unique sentinel, until a queue pickles it and the worker gets a stranger. Here is which sentinels keep their identity across processes, and why

**By Tihomir Manushev**

*Dec 3, 2026 · 9 min read*

---

A billing service turns smart-meter readings into invoice lines on a background thread. Someone moves the work to processes to get past the GIL, and the diff is tiny: `threading.Thread` becomes `multiprocessing.Process`, `queue.Queue` becomes `multiprocessing.Queue`. Every reading still gets billed. But the deploy script now waits for its timeout on every restart, and the worker leaves one odd line in the output: `skipped <object object at 0x7e8983d78610>`.

That object is the worker's own stop signal. The code used `DONE = object()` as a sentinel, a value that can never collide with real data, and checked for it with `is`. Inside one process, that's the right idiom. Across a process boundary, the check never succeeds, because what comes out of the queue is not the object that went in.

This article reproduces the hang, uses `pickletools` to show why `object()` loses its identity, tests eight candidate sentinels under `fork` and `spawn`, and builds a worker pool that shuts down cleanly with one pill per worker. It ends with the `sentinel` builtin that Python 3.15 adds for exactly this. The code ran on Python 3.12.3 on Linux, and the pool was checked on 3.14 too.

---

### A Sentinel That Works Fine in One Process

A **sentinel** is a value that means "stop" instead of "here is data". In a worker loop it's often called a **poison pill**: the producer puts it on the queue after the last job, and the worker exits when it pulls it off. The pill must be something the data can never contain, which is why `object()` is so popular. It's a fresh object with no value, equal to nothing but itself.

```python
import queue
import threading

DONE = object()
RATE_PER_KWH = 0.31


def bill_meters(readings: queue.Queue, bills: list[str]) -> None:
    """Turn meter readings into bill lines until DONE arrives."""
    while True:
        item = readings.get()

        if item is DONE:
            break

        meter_id, kwh = item
        bills.append(f"{meter_id}: {kwh * RATE_PER_KWH:.2f}")


readings: queue.Queue = queue.Queue()
bills: list[str] = []
worker = threading.Thread(target=bill_meters, args=(readings, bills))
worker.start()

for reading in [("M-104", 212.0), ("M-221", 87.5), ("M-318", 403.25)]:
    readings.put(reading)

readings.put(DONE)
worker.join()

print(bills)  # ['M-104: 65.72', 'M-221: 27.12', 'M-318: 125.01']
print(worker.is_alive())  # False
```

`queue.Queue` stores references. The worker receives the very object the main thread created, `item is DONE` holds, and `join` returns at once.

---

### Same Code, Two Processes, No Exit

Here is the process version. It adds one thing a production worker usually has: a bad reading gets logged and skipped instead of killing the loop.

```python
import multiprocessing as mp

DONE = object()
RATE_PER_KWH = 0.31


def bill_meters(readings: mp.Queue, bills: mp.Queue) -> None:
    """Turn meter readings into bill lines until DONE arrives."""
    while True:
        item = readings.get()

        if item is DONE:
            break

        try:
            meter_id, kwh = item
            bills.put(f"{meter_id}: {kwh * RATE_PER_KWH:.2f}")
        except (TypeError, ValueError) as exc:
            bills.put(f"skipped {item!r}: {exc}")


if __name__ == "__main__":
    readings: mp.Queue = mp.Queue()
    bills: mp.Queue = mp.Queue()
    worker = mp.Process(target=bill_meters, args=(readings, bills))
    worker.start()

    for reading in [("M-104", 212.0), ("M-221", 87.5), ("M-318", 403.25)]:
        readings.put(reading)

    readings.put(DONE)
    worker.join(timeout=3)

    for _ in range(4):
        print(bills.get())

    # M-104: 65.72
    # M-221: 27.12
    # M-318: 125.01
    # skipped <object object at 0x7e8983d78610>: cannot unpack non-iterable object object

    print(worker.is_alive())  # True
    worker.terminate()
```

The three bills arrive, and then the pill comes through as a fourth "reading". The `is` check fails, the unpacking raises `TypeError`, the handler logs it, and the worker goes back to `get()` to wait for a job that will never come. `join(timeout=3)` gives up after three seconds and the worker is still alive. Without the `timeout`, the parent would wait forever. Without the `try`, the worker would crash with that confusing `cannot unpack` message instead. Either way, the pill never acts as a pill.

---

### Same Name, Different Object

`multiprocessing.Queue` can't share references between processes, since each one has its own memory. It **pickles** every item into bytes, sends them through a pipe, and unpickles them on the other side. So the question is what unpickling `object()` produces, and how it compares with the child's own `DONE`.

```python
import multiprocessing as mp

DONE = object()


def report(inbox: mp.Queue, parent_id: int) -> None:
    """Compare the child's DONE and the received one with the parent's."""
    received = inbox.get()
    print(id(DONE) == parent_id, received is DONE)


if __name__ == "__main__":
    for method in ["fork", "spawn"]:
        ctx = mp.get_context(method)
        inbox = ctx.Queue()
        child = ctx.Process(target=report, args=(inbox, id(DONE)))
        child.start()
        inbox.put(DONE)
        child.join()

    # True False   (fork)
    # False False  (spawn)
```

The two start methods fail for different reasons. Under `fork`, the child is a copy of the parent's memory, so its `DONE` is the parent's object at the same address. The received pill is still a different object, because unpickling built a new one. Under `spawn`, the child starts a fresh interpreter and imports the module again, which runs `DONE = object()` a second time, so even its own `DONE` is new. Whatever the start method, the pill from the queue is never the child's `DONE`.

The start method also varies across platforms and versions. On Linux, 3.12 defaults to `fork`, but 3.14 switched it to `forkserver`. macOS and Windows use `spawn`. A sentinel that depends on one of them is a bug that waits for an upgrade.

---

### What Pickle Writes for `object()`

`pickletools.dis` prints a pickle's instructions, so you can read what the unpickler will do:

```python
import pickle
import pickletools

DONE = object()

pickletools.dis(pickle.dumps(DONE))
pickletools.dis(pickle.dumps(...))

print(pickle.loads(pickle.dumps(DONE)) is DONE)  # False
print(pickle.loads(pickle.dumps(...)) is ...)  # True
```

Trimmed to the opcodes, the two listings are:

```text
object():                               Ellipsis:
  'builtins'  'object'  STACK_GLOBAL      'builtins'  'Ellipsis'  STACK_GLOBAL
  EMPTY_TUPLE  NEWOBJ                     STOP
  STOP
```

Both start the same way: find a global by module and name. For `object()`, the global is the *class* `object`, and the next two opcodes say "call it with no arguments", so the unpickler builds a new instance. For `...`, the global is the `Ellipsis` object itself, and the instructions end there. `(...).__reduce__()` returns the plain string `'Ellipsis'`, which is how an object tells pickle "I am a global, save my name, not my contents".

That's the whole rule. A value keeps its identity across processes only when its pickle **looks up an existing object by name**. If unpickling ends in a call that makes something new, every trip makes a new copy.

---

### Eight Candidates, One Rule

The test below sends eight candidate sentinels through a queue under both start methods and compares each with the child's own copy, both with `is` and with `==`:

```python
import enum
import multiprocessing as mp
from dataclasses import dataclass


class Signal(enum.Enum):
    """Control messages for a worker."""

    DONE = enum.auto()


class Done:
    """A class used as its own sentinel, never instantiated."""


class Marker:
    """A plain class whose instances mark the end."""


@dataclass(frozen=True)
class Shutdown:
    """A pill that carries a reason."""

    reason: str


class NamedSentinel:
    """A sentinel that pickles as a reference to its module-level name."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return self.name

    def __reduce__(self) -> str:
        return self.name


END = NamedSentinel("END")

CANDIDATES = {
    "object()": object(),
    "Marker()": Marker(),
    "Shutdown('deploy')": Shutdown("deploy"),
    "None": None,
    "...": ...,
    "Signal.DONE": Signal.DONE,
    "Done (the class)": Done,
    "END (custom __reduce__)": END,
}


def check(inbox: mp.Queue, verdicts: mp.Queue) -> None:
    """Compare each arrival with this process's own copy."""
    for label, mine in CANDIDATES.items():
        received = inbox.get()
        verdicts.put((label, received is mine, received == mine))


if __name__ == "__main__":
    for method in ["fork", "spawn"]:
        ctx = mp.get_context(method)
        inbox, verdicts = ctx.Queue(), ctx.Queue()
        child = ctx.Process(target=check, args=(inbox, verdicts))
        child.start()

        for value in CANDIDATES.values():
            inbox.put(value)

        print(f"--- {method}")

        for _ in CANDIDATES:
            label, same, equal = verdicts.get()
            print(f"{label:<24} is: {same!s:<5}  ==: {equal}")

        child.join()
```

Both start methods printed the same table:

```text
object()                 is: False  ==: False
Marker()                 is: False  ==: False
Shutdown('deploy')       is: False  ==: True
None                     is: True   ==: True
...                      is: True   ==: True
Signal.DONE              is: True   ==: True
Done (the class)         is: True   ==: True
END (custom __reduce__)  is: True   ==: True
```

The top three are instances that pickle rebuilds. `object()` and `Marker()` compare by identity, so they fail `==` as well. The frozen dataclass fails `is` but passes `==`, because `@dataclass` writes an `__eq__` that compares fields. A worker can still recognise it with `match job: case Shutdown(reason=why):`, and the pill can carry data, such as why the shutdown happened.

The bottom five are all looked up by name. `None` has its own opcode. Classes and functions are always pickled as a module and a qualified name. `NamedSentinel` uses the same trick as `Ellipsis`, returning a string from `__reduce__`. The enum member is the interesting one: its pickle is a call, `Signal(1)`, but `Enum`'s metaclass answers that call by returning the existing member instead of building a new one. A call is fine, then, as long as it returns the canonical object.

---

### One Pill per Worker

With a sentinel that survives, the pool needs one more rule: every worker eats exactly one pill and stops, so N workers need N pills, queued after the last job. Send one pill to three workers and only one of them exits. In my run, the other two were still blocked in `get()` two seconds after the queue had drained.

The parent also has to know when to stop reading results, which is the same problem in the other direction. So each worker sends back its own `DONE` with its process ID, and the parent counts them:

```python
import enum
import multiprocessing as mp
import os
from multiprocessing.queues import Queue

RATE_PER_KWH = 0.31
WORKERS = 3


class Signal(enum.Enum):
    """Control messages that keep their identity across processes."""

    DONE = enum.auto()


type Reading = tuple[str, float | None]
type Job = Reading | Signal


def bill_meters(jobs: Queue, results: Queue) -> None:
    """Bill readings until DONE, then report this worker finished."""
    while True:
        job: Job = jobs.get()

        if job is Signal.DONE:
            break

        meter_id, kwh = job

        if kwh is None:
            results.put((meter_id, "estimated"))
        else:
            results.put((meter_id, f"{kwh * RATE_PER_KWH:.2f}"))

    results.put((Signal.DONE, os.getpid()))


def run(readings: list[Reading], pills: int) -> dict[str, str]:
    """Bill every reading with a pool of WORKERS processes."""
    jobs: Queue = mp.Queue()
    results: Queue = mp.Queue()
    workers = [mp.Process(target=bill_meters, args=(jobs, results))
               for _ in range(WORKERS)]

    for worker in workers:
        worker.start()

    for reading in readings:
        jobs.put(reading)

    for _ in range(pills):
        jobs.put(Signal.DONE)

    bills: dict[str, str] = {}
    finished = 0

    while finished < WORKERS:
        first, second = results.get()

        if first is Signal.DONE:
            finished += 1
        else:
            bills[first] = second

    for worker in workers:
        worker.join()

    return bills


if __name__ == "__main__":
    readings: list[Reading] = [
        ("M-104", 212.0), ("M-221", 87.5), ("M-318", None),
        ("M-402", 403.25), ("M-517", 19.0), ("M-633", 150.0),
    ]
    bills = run(readings, pills=WORKERS)
    print(len(bills))  # 6
    print(bills["M-318"], bills["M-402"])  # estimated 125.01
```

Notice `("M-318", None)`. A meter that failed to report sends `None` as its reading, so `None` is real data here and can't double as the stop signal. That's the usual reason to reach for a dedicated sentinel, and the enum reads well at the call site: `job is Signal.DONE` says what it means. Results arrive in whatever order the workers finish, so `bills` is a dict keyed by meter, and the loop counts finished workers rather than results. Counting results works only until a worker crashes partway through. The pool printed the same two lines on 3.12 (`fork`) and 3.14 (`forkserver`).

`ProcessPoolExecutor` does the same thing internally. Its workers stop when they read `None` from the call queue, which is safe there because every real call item is a wrapper object, and each worker reports its PID on the way out. If you don't need control over the loop itself, use the executor and leave this bookkeeping to it.

---

### Where the Rule Still Bites

Looking an object up by name only works if the name exists in the other process. Define the enum inside the `if __name__ == "__main__":` block, which the child never runs, and the pickle names a class the child doesn't have:

```python
import enum
import multiprocessing as mp


def drain(inbox: mp.Queue) -> None:
    """Read one message and show it."""
    print(inbox.get())


if __name__ == "__main__":
    class Signal(enum.Enum):
        """Defined where the child never looks."""

        DONE = enum.auto()

    ctx = mp.get_context("spawn")
    inbox = ctx.Queue()
    child = ctx.Process(target=drain, args=(inbox,))
    child.start()
    inbox.put(Signal.DONE)
    child.join()
    print(child.exitcode)  # 1
```

The child dies with `AttributeError: Can't get attribute 'Signal' on <module '__mp_main__'>`. Under `spawn` the main script is imported as `__mp_main__`, with the guarded block skipped. Under `fork` the same code happens to work, because the child inherits the class along with the rest of memory, which is exactly why it slips through testing on Linux. Keep sentinels at module level.

The pickle contract also has to hold in the other direction: the name must point back to the same object. `NamedSentinel("END")` only works because it's assigned to `END`. Give it a different variable name and pickling fails.

---

### Python 3.15 Ships a Sentinel That Travels

Python 3.15 adds `sentinel` as a builtin, from PEP 661, and it pickles by name like the `NamedSentinel` above. I ran this on 3.15.0rc3:

```python
import pickle

DONE = sentinel("DONE")
FINISHED = sentinel("END")

print(DONE)  # DONE
print(pickle.loads(pickle.dumps(DONE)) is DONE)  # True

try:
    pickle.dumps(FINISHED)
except pickle.PicklingError as exc:
    print(exc)  # Can't pickle END: it's not found as __main__.END
```

It has a readable repr, keeps its identity through pickle, and fails loudly at pickling time when the name doesn't match the variable, instead of quietly turning into a stranger. Until you can require 3.15, an `Enum` member gives you the same guarantees on any version.

---

### Conclusion

`object()` is a fine sentinel for threads and coroutines, which share memory. Across processes, every value goes through pickle, and pickle either finds an existing object by name or builds a new one. `object()` gets built, so `item is DONE` is never true on the other side, and the worker either crashes on its own stop signal or waits forever.

Pick a sentinel that pickle looks up: an `Enum` member, `Ellipsis` if your data can't contain it, a class, or the 3.15 `sentinel`. Define it at module level, send one pill per worker after the last job, and have each worker report back so the parent knows when it's done. If you want to check a candidate, `pickle.loads(pickle.dumps(x)) is x` takes one line.
