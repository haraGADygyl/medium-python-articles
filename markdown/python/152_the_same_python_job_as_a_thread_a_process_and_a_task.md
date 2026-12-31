# The Same Python Job as a Thread, a Process and a Task

#### Three supervisors that look alike on the page. One came back with an empty log, one hid the crash, and one custom exception took down a whole pool

**By Tihomir Manushev**

*Dec 31, 2026 · 9 min read*

---

A pottery studio fires its kiln under a small Python script. A background thread records the temperature every 50 ms while the main thread runs the firing, and at the end the script saves the log. It works. Then someone changes `threading.Thread` to `multiprocessing.Process`, because the two classes take the same arguments and have the same methods. The script still runs, exits with code 0, and saves an empty log.

Python made the three ways to run a background job look alike on purpose. `Process` copies the `Thread` interface, and an asyncio `Task` follows the same outline: start it, do your own work, stop it, wait for it. The outline hides four differences: when the worker starts, whether it sees your objects, where its result and its errors go, and what happens when you stop it.

Below, one supervisor runs in all three models, first when everything goes well and then when the sensor fails. The output comes from Python 3.12.3 on Linux, and I checked the behavior on 3.14 too.

---

### One Supervisor, Written Three Times

The thread and the process share one logger function, which checks a stop event between readings. The coroutine version has no event, because the supervisor can cancel it:

```python
import asyncio
import multiprocessing
import threading
import time
from multiprocessing.synchronize import Event as ProcessEvent


def log_kiln(stop: threading.Event | ProcessEvent,
             readings: list[int]) -> None:
    """Record the kiln temperature every 50 ms until told to stop."""
    while not stop.wait(0.05):
        readings.append(600 + 15 * len(readings))


async def log_kiln_async(readings: list[int]) -> None:
    """The same logger as a coroutine, stopped by cancellation."""
    while True:
        await asyncio.sleep(0.05)
        readings.append(600 + 15 * len(readings))


def fire_with_thread() -> list[int]:
    """Run the logger in a thread for the length of one firing."""
    readings: list[int] = []
    stop = threading.Event()
    logger = threading.Thread(target=log_kiln, args=(stop, readings))
    logger.start()
    time.sleep(0.52)  # the firing
    stop.set()
    logger.join()

    return readings


def fire_with_process() -> list[int]:
    """Run the logger in a child process for the length of one firing."""
    readings: list[int] = []
    stop = multiprocessing.Event()
    logger = multiprocessing.Process(target=log_kiln, args=(stop, readings))
    logger.start()
    time.sleep(0.52)  # the firing
    stop.set()
    logger.join()

    return readings


async def fire_with_task() -> list[int]:
    """Run the logger as an asyncio task for the length of one firing."""
    readings: list[int] = []
    logger = asyncio.create_task(log_kiln_async(readings))
    await asyncio.sleep(0.52)  # the firing
    logger.cancel()

    try:
        await logger
    except asyncio.CancelledError:
        pass

    return readings


if __name__ == "__main__":
    for label, log in (("thread", fire_with_thread()),
                       ("process", fire_with_process()),
                       ("task", asyncio.run(fire_with_task()))):
        print(f"{label:8} {len(log):2} readings, last {log[-1:]}")
# thread   10 readings, last [735]
# process   0 readings, last []
# task     10 readings, last [735]
```

The thread and process supervisors differ only in the module name. The process did its job: it took ten readings and appended them to a list. That list was the child's copy, and it disappeared when the child exited. `readings` in the parent was never touched.

The stop event did cross the boundary, which makes the bug harder to spot. `multiprocessing.Event` is built on operating system semaphores, so both sides see the same flag. A plain list has nothing like that behind it. Nothing warns you, because appending to a copy is perfectly legal.

---

### When the Worker Really Starts

`start()` and `create_task()` look like the same step. This script measures the time from that call to the worker's first line:

```python
import asyncio
import multiprocessing
import statistics
import threading
import time
from collections.abc import Callable
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess

type Worker = threading.Thread | BaseProcess


def stamp(sender: Connection) -> None:
    """Send back the moment this worker ran its first line."""
    sender.send(time.perf_counter())


def start_delay(make_worker: Callable[..., Worker]) -> float:
    """Return milliseconds from start() to the worker's first line."""
    receiver, sender = multiprocessing.Pipe(duplex=False)
    worker = make_worker(target=stamp, args=(sender,))
    asked = time.perf_counter()
    worker.start()
    first_line = receiver.recv()
    worker.join()

    return (first_line - asked) * 1000


async def task_delay(setup_ms: float) -> float:
    """Return milliseconds from create_task() to the task's first line."""
    async def stamp_here() -> float:
        return time.perf_counter()

    asked = time.perf_counter()
    task = asyncio.create_task(stamp_here())
    time.sleep(setup_ms / 1000)  # the supervisor keeps working
    first_line = await task

    return (first_line - asked) * 1000


if __name__ == "__main__":
    fork = multiprocessing.get_context("fork").Process
    spawn = multiprocessing.get_context("spawn").Process

    for label, maker in (("thread", threading.Thread),
                         ("process, fork", fork),
                         ("process, spawn", spawn)):
        delay = statistics.median(start_delay(maker) for _ in range(30))
        print(f"{label:21} {delay:7.2f} ms")

    for setup_ms in (0, 200):
        delay = statistics.median(
            asyncio.run(task_delay(setup_ms)) for _ in range(5))
        print(f"task, {setup_ms:3} ms of setup {delay:7.2f} ms")
# thread                   0.04 ms
# process, fork            1.41 ms
# process, spawn          55.20 ms
# task,   0 ms of setup    0.06 ms
# task, 200 ms of setup  200.10 ms
```

A thread is running almost at once. A process depends on the start method. `fork` clones the parent in about a millisecond, while `spawn` boots a new interpreter and imports your script again, which took 55 ms for this tiny one. `spawn` is the default on macOS and Windows. Linux used `fork` until Python 3.14 switched it to `forkserver`.

The last line is the one to remember. `create_task()` only puts the task in the event loop's queue. The task can't run until the supervisor reaches an `await` that suspends, so 200 ms of ordinary setup code delays its first line by 200 ms. A logger that has to cover the start of a firing may miss it.

---

### What Happens When the Worker Fails

Now the thermocouple comes loose, and the worker raises:

```python
import asyncio
import multiprocessing
import threading


def read_probe() -> int:
    """Read a thermocouple that has come loose."""
    raise ValueError("probe B2 returned no signal")


async def read_probe_async() -> int:
    """The same loose thermocouple, read from a coroutine."""
    raise ValueError("probe B2 returned no signal")


async def await_reader() -> None:
    """Start the failing read as a task and wait for it."""
    reader = asyncio.create_task(read_probe_async())

    try:
        await reader
    except ValueError as error:
        print(f"Task: caught {error}")


if __name__ == "__main__":
    for worker_type in (threading.Thread, multiprocessing.Process):
        reader = worker_type(target=read_probe)
        reader.start()
        outcome = reader.join()
        exit_code = getattr(reader, "exitcode", "n/a")
        print(f"{worker_type.__name__}: join() gave {outcome}, "
              f"exit code {exit_code}")

    asyncio.run(await_reader())
# Thread: join() gave None, exit code n/a
# Process: join() gave None, exit code 1
# Task: caught probe B2 returned no signal
```

The thread and the process each print a traceback to stderr, left out here, and that is all the reporting you get. `join()` waits for a worker to end and says nothing about how it ended. The supervisor carries on, and the script exits with code 0. With a process you can at least check `exitcode`. A thread has no equivalent. Return values are lost the same way: whatever `read_probe` returns, neither class keeps it.

If you're stuck with bare threads, set `threading.excepthook`. Python calls it with the exception type, the value and the thread whenever a thread dies of an uncaught error, so one function can send every such crash to your logging or alerting. It still runs in the dying thread, not in the supervisor, so the supervisor has to check something the hook records.

A `Task` stores its result or its exception, and `await` hands it over. That makes it look like the safe choice, and it is, as long as you do await it.

---

### The `cancel()` That Hides a Crash

Plenty of supervisors end with `logger.cancel()` and return, on the theory that nobody cares what a cancelled logger has to say. Here the logger dies in the middle of the firing, before the cancel:

```python
import asyncio


async def log_until_failure(readings: list[int]) -> None:
    """Log two readings, then lose the probe."""
    for celsius in (600, 615):
        await asyncio.sleep(0.05)
        readings.append(celsius)

    raise ValueError("probe B2 returned no signal")


async def fire(await_logger: bool) -> None:
    """Run a firing whose logger dies partway through."""
    readings: list[int] = []
    logger = asyncio.create_task(log_until_failure(readings))
    await asyncio.sleep(0.3)  # the firing
    print(f"cancel() returned {logger.cancel()}, {len(readings)} readings")

    if await_logger:
        await logger


for await_logger in (False, True):
    try:
        asyncio.run(fire(await_logger))
        print("firing finished")
    except ValueError as error:
        print(f"firing failed: {error}")
# cancel() returned False, 2 readings
# firing finished
# cancel() returned False, 2 readings
# firing failed: probe B2 returned no signal
```

The first run lost most of its log and printed nothing about it, not even on stderr. That surprised me, because asyncio normally logs `Task exception was never retrieved` when a failed task is thrown away. Delete the `cancel()` call and the message comes back. Calling `cancel()` on a finished task returns `False` and changes nothing about the outcome, but it also clears the flag that triggers the warning. So the cleanup line silenced the only report of the crash, and here the task was quieter than the thread.

The fix is the second run: always await a task after cancelling it, and catch only `CancelledError`. The supervisor in the first section does exactly that.

Awaiting also covers a second trap. The event loop keeps only a weak reference to a task, so if you call `create_task()` and drop the result, the garbage collector may remove the task before it finishes. Keep the task in a variable or a set for as long as it should run.

`asyncio.TaskGroup` goes further, and neither threads nor processes have anything like it. A failing task interrupts the supervisor itself:

```python
import time


async def fire_in_group() -> None:
    """Run the same firing, with the logger in a task group."""
    readings: list[int] = []
    started = time.perf_counter()

    try:
        async with asyncio.TaskGroup() as group:
            logger = group.create_task(log_until_failure(readings))
            await asyncio.sleep(0.3)  # the firing
            logger.cancel()
    except* ValueError as failures:
        took = (time.perf_counter() - started) * 1000
        print(f"stopped after {took:.0f} ms: {failures.exceptions[0]}")


asyncio.run(fire_in_group())
# stopped after 100 ms: probe B2 returned no signal
```

The firing stopped at 100 ms, when the probe failed, instead of running to 300 ms with nobody watching the temperature.

---

### One Interface for Threads and Processes

For threads and processes, `concurrent.futures` supplies what `join()` leaves out. The worker returns its log instead of filling in a shared list, and the `Future` carries the value or the exception back:

```python
import multiprocessing
import time
from concurrent.futures import (Executor, ProcessPoolExecutor,
                                ThreadPoolExecutor)
from threading import Event


def log_and_return(stop: Event) -> list[int]:
    """Record temperatures until told to stop, then return them."""
    readings: list[int] = []

    while not stop.wait(0.05):
        readings.append(600 + 15 * len(readings))

    return readings


def fire_in_pool(pool_type: type[Executor], stop: Event) -> list[int]:
    """Run the logger in any executor for the length of one firing."""
    with pool_type(max_workers=1) as pool:
        logger = pool.submit(log_and_return, stop)
        time.sleep(0.52)  # the firing
        stop.set()

        return logger.result()


if __name__ == "__main__":
    with multiprocessing.Manager() as manager:
        for pool_type, stop in ((ThreadPoolExecutor, Event()),
                                (ProcessPoolExecutor, manager.Event())):
            log = fire_in_pool(pool_type, stop)
            print(f"{pool_type.__name__}: {len(log)} readings")
# ThreadPoolExecutor: 10 readings
# ProcessPoolExecutor: 10 readings
```

Both now return ten readings from the same supervisor. One difference still leaks through: a plain `multiprocessing.Event` can't be passed to `submit()`, which raises a `RuntimeError`, so the process version uses a manager's event. That one lives in a separate manager process, and every `wait` or `set` is a message to it. At one check every 50 ms the cost doesn't matter, but in a tight loop it would.

The other leak is worse. Results and exceptions from a process pool travel by pickle, and a very ordinary exception class doesn't survive the trip:

```python
class ProbeError(Exception):
    """A thermocouple reported a temperature the kiln can't reach."""

    def __init__(self, probe: str, celsius: int) -> None:
        super().__init__(f"{probe} reported {celsius} °C")
        self.probe = probe
        self.celsius = celsius


def check_probe(probe: str, celsius: int) -> str:
    """Reject impossible temperatures."""
    if celsius > 1400:
        raise ProbeError(probe, celsius)

    time.sleep(0.2)

    return f"{probe} ok"


def survey(pool_type: type[Executor]) -> None:
    """Check three probes in a pool and report each outcome."""
    print(pool_type.__name__)

    with pool_type(max_workers=3) as pool:
        checks = [pool.submit(check_probe, probe, celsius)
                  for probe, celsius in (("A1", 1180), ("B2", 9999),
                                         ("C3", 1175))]

        for check in checks:
            try:
                print(f"  {check.result()}")
            except Exception as error:
                print(f"  {type(error).__name__}: {str(error)[:41]}")


if __name__ == "__main__":
    survey(ThreadPoolExecutor)
    survey(ProcessPoolExecutor)
# ThreadPoolExecutor
#   A1 ok
#   ProbeError: B2 reported 9999 °C
#   C3 ok
# ProcessPoolExecutor
#   BrokenProcessPool: A process in the process pool was termina
#   BrokenProcessPool: A process in the process pool was termina
#   BrokenProcessPool: A process in the process pool was termina
```

One bad probe took the two good ones down with it, and `ProbeError` is never mentioned. An exception is rebuilt by calling its class with whatever is in `args`. Here, that is one formatted string, while `__init__` wants two arguments. The rebuild raises `TypeError` in the parent while it reads the result, and the executor treats the pool as broken. The message about a terminated process points you at the wrong problem. The real `TypeError` is in the exception's `__cause__`.

Give `super().__init__()` the same arguments your own `__init__` takes, and build the text in `__str__`:

```python
import pickle


class PortableProbeError(Exception):
    """The same error, able to cross a process boundary."""

    def __init__(self, probe: str, celsius: int) -> None:
        super().__init__(probe, celsius)
        self.probe = probe
        self.celsius = celsius

    def __str__(self) -> str:
        return f"{self.probe} reported {self.celsius} °C"


copy = pickle.loads(pickle.dumps(PortableProbeError("B2", 9999)))

print(copy)  # B2 reported 9999 °C
```

That round trip makes a good one-line unit test for any exception a worker might raise.

---

### Stopping, and Being Interrupted

The three also differ in who can stop them. A thread has no kill method, so it has to check a flag. A task gets `CancelledError` at an `await`, and its `finally` blocks run. A process can be killed from outside, and it gets no chance to clean up:

```python
import multiprocessing
import time


def hold_temperature() -> None:
    """Hold the kiln hot and switch the burner off at the end."""
    try:
        time.sleep(10)
    finally:
        print("burner off", flush=True)


if __name__ == "__main__":
    holder = multiprocessing.Process(target=hold_temperature)
    holder.start()
    time.sleep(0.2)
    holder.terminate()
    holder.join()
    print(f"exit code {holder.exitcode}")  # exit code -15
```

`burner off` never appears. On Linux and macOS, `terminate()` sends `SIGTERM`, whose default action ends the process without running `finally`. Use the stop event first and keep `terminate()` for a worker that ignores it.

The same split decides whether you need locks. The interpreter can switch threads at points your source code doesn't show, and those points change between Python versions, so shared data needs a lock. A task gives up control only at an `await`, so the code between two awaits runs without interference from other tasks. A process shares nothing by default, which removes the race and the shared list together.

---

### Conclusion

`Thread`, `Process` and `Task` share an outline, and the outline is the least important part. Before you swap one for another, check four things. Does the worker change an object you read later? Return it instead. Does anything look at the worker's exception? Use a `Future`, or await the task, even after `cancel()`. Can the arguments, results and exceptions all be pickled? And does the worker clean up when you stop it?

Pick the model by the work: tasks for many waits, threads for blocking libraries, processes for CPU-heavy Python. Then make the worker fail on purpose, once, and see whether the supervisor notices.
