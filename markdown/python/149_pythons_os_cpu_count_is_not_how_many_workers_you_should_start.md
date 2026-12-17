# Python's os.cpu_count() Is Not How Many Workers You Should Start

#### In a container limited to 2 CPUs, the default pool of 12 workers finished 58 jobs a second. Two workers finished 107. How to find the right number, and why Python can't see it

**By Tihomir Manushev**

*Dec 17, 2026 · 10 min read*

---

A CPU-bound matching job runs in a container with a limit of 2 CPUs. The code says `ProcessPoolExecutor()` with no arguments, so Python picks the pool size. It picks 12, because the host has 12 CPUs. You would expect ten useless workers and no other harm. Instead, the job runs at 58 matches a second, and with two workers it runs at 107.

The default made the job almost twice as slow. `os.cpu_count()` isn't broken. It answers "how many logical CPUs does this system have?", and the pool needed the answer to a different question: how much work can my process really do at once?

Three things separate the two: hyperthreads that aren't full cores, CPU affinity, and the container's quota. This article measures each one on a six-core, twelve-thread AMD Ryzen 5 3600, with the official `python:3.12-slim` image (Python 3.12.16), and ends with a short function that gets the number right.

---

### Four Ways to Ask for a CPU Count

This script, `counts.py`, prints everything Python and Linux will say about CPUs, and then how many workers a default pool starts:

```python
import multiprocessing as mp
import os
import sys
from pathlib import Path


def report() -> None:
    """Print every CPU count this process can ask for."""
    quota = Path("/sys/fs/cgroup/cpu.max")
    per_process = getattr(os, "process_cpu_count", lambda: "not in 3.12")

    print("Python           ", sys.version.split()[0])
    print("cpu_count        ", os.cpu_count())
    print("process_cpu_count", per_process())
    print("sched_getaffinity", len(os.sched_getaffinity(0)))
    print("cpu.max          ", quota.read_text().strip())

    with mp.Pool():
        print("default pool     ", len(mp.active_children()), "workers")


if __name__ == "__main__":
    report()
```

I ran it with a quota (`--cpus=2`) and with pinning (`--cpuset-cpus=0,1`), on Python 3.12 and on 3.14:

```bash
docker run --rm --cpus=2 -v "$PWD":/lab -w /lab python:3.12-slim python counts.py
docker run --rm --cpuset-cpus=0,1 -v "$PWD":/lab -w /lab python:3.14-slim python counts.py
```

The output, with the four runs side by side:

```text
                   3.12         3.12         3.14         3.14
                   --cpus=2     --cpuset     --cpus=2     --cpuset
cpu_count          12           12           12           12
process_cpu_count  not in 3.12  not in 3.12  12           2
sched_getaffinity  12           2            12           2
cpu.max            200000       max          200000       max
default pool       12 workers   12 workers   12 workers   2 workers
```

Both containers are allowed two CPUs, in different ways. `--cpuset-cpus` sets the **affinity**, the list of CPUs the process may run on. `os.sched_getaffinity(0)` sees it on Linux, and so does `os.process_cpu_count()`, added in Python 3.13. The same release switched the default size of `ProcessPoolExecutor` and `multiprocessing.Pool` to that function, which is why only the last column starts two workers.

`--cpus=2` sets a **quota**. The process may run on all 12 CPUs, but all its threads and children together get 200,000 microseconds of CPU time in every 100,000 microsecond period. A Kubernetes CPU limit is the same mechanism. No Python function reports it: 3.14 starts 12 workers here too, and the source of the 3.15 release candidate doesn't read `cpu.max` either. The kernel says "two CPUs" in a text file, and Python never opens it.

---

### Twelve CPUs, Six Cores

Start without any limit. My machine reports 12 CPUs, but it has six physical cores, and each one presents itself as two. The two **hyperthreads** share one core's execution units and caches, so the second one only adds what the first one leaves unused.

How much is that? It depends on the work, so `curve.py` measures two kinds. `match` computes the edit distance between two supplier names in pure Python, and `digest` hashes 40 MiB in C:

```python
import hashlib
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import partial

JOBS = 600
BLOCK = bytes(1 << 20)

type Work = Callable[[int], object]


def match(seed: int) -> int:
    """Count the edits between two supplier names, in pure Python."""
    left = f"{seed:04d} Nordhavn Marine Supplies ApS " * 8
    right = f"{seed:04d} Nordhaven Marine Supply A/S " * 8
    above = list(range(len(right) + 1))

    for row, a in enumerate(left, 1):
        line = [row]

        for col, b in enumerate(right, 1):
            line.append(min(above[col] + 1, line[-1] + 1,
                            above[col - 1] + (a != b)))

        above = line

    return above[-1]


def digest(seed: int) -> str:
    """Hash 40 MiB in C, starting from the seed."""
    state = hashlib.sha256(seed.to_bytes(4))

    for _ in range(40):
        state.update(BLOCK)

    return state.hexdigest()


def timed(work: Work, seed: int) -> tuple[float, float]:
    """Run one job and return its wall time and its CPU time."""
    wall, cpu = time.perf_counter(), time.process_time()
    work(seed)

    return time.perf_counter() - wall, time.process_time() - cpu


def trial(work: Work, workers: int) -> tuple[float, float, float]:
    """Return jobs per second, CPU ms per job and the 95th percentile."""
    job = partial(timed, work)

    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(job, range(workers * 4)))  # start every worker first
        start = time.perf_counter()
        laps = list(pool.map(job, range(JOBS)))
        elapsed = time.perf_counter() - start

    walls = sorted(wall for wall, _ in laps)
    cpu = sum(cpu for _, cpu in laps)

    return JOBS / elapsed, cpu / JOBS * 1000, walls[JOBS * 95 // 100] * 1000


if __name__ == "__main__":
    chosen = {"match": match, "digest": digest}[sys.argv[1]]
    print("workers  jobs/s  CPU ms/job  p95 ms")

    for size in map(int, sys.argv[2:]):
        rate, cpu_ms, p95 = max(trial(chosen, size) for _ in range(5))
        print(f"{size:7} {rate:7.0f} {cpu_ms:11.1f} {p95:7.0f}", flush=True)
```

Each trial starts the workers, warms them up, and then times 600 jobs. Every job also measures its own CPU time with `time.process_time()`, which turns out to be the most useful column. The script keeps the best of five trials, because my desktop was running other programs. Here is the pure-Python job with no container limits:

```text
$ python curve.py match 1 2 4 6 8 12 24
workers  jobs/s  CPU ms/job  p95 ms
      1      54        18.4      19
      2     108        18.4      19
      4     209        18.9      20
      6     309        19.2      20
      8     318        24.8      35
     12     330        34.3      42
     24     334        34.6     104
```

Up to six workers, scaling is nearly perfect: 5.7 times the speed of one. After that the curve goes flat. Doubling the pool from 6 to 12 gives 7% more throughput, and each job takes twice as long, because it now shares a core. The CPU time per job shows it: 19 ms on a core of its own, 34 ms on a shared one. The work hasn't changed. A CPU-second on a shared core simply buys about half as much.

With 24 workers, throughput stays the same and the 95th percentile climbs to 104 ms, because the processes now wait in line for a CPU.

The hashing job draws a different curve:

```text
$ python curve.py digest 1 2 4 6 8 12 24
workers  jobs/s  CPU ms/job  p95 ms
      1      48        20.6      21
      2      96        20.8      21
      4     189        21.0      21
      6     280        21.3      21
      8     361        21.9      23
     12     509        22.6      24
     24     507        22.6      67
```

Here the second hyperthread is almost a full core. Going from 6 to 12 workers adds 82%, and the CPU time per job hardly moves. On the same machine, "use 6" is right for one function and wrong for the other. That's why no constant, and no formula like "cores minus one", can replace a measurement.

Affinity has the same trap in miniature. Pinned to CPUs 0 and 6, which are two halves of one core on this machine, two workers ran `match` at 59 jobs a second. Pinned to CPUs 0 and 1, two separate cores, they ran at 106. `sched_getaffinity` returns 2 in both cases.

---

### The Quota Punishes Extra Workers

Now the container from the introduction, with `--cpus=2`:

```text
$ python curve.py match 1 2 4 6 12
workers  jobs/s  CPU ms/job  p95 ms
      1      53        18.7      21
      2     107        18.5      20
      4     100        19.6      72
      6     100        19.8      90
     12      58        33.9     288
```

Two things go wrong here, one after the other.

The first is **throttling**. A quota doesn't slow your processes down evenly. It lets them run at full speed until the period's budget is spent, then stops all of them until the next period. Six workers burn 200 ms of CPU time in about 33 ms, then freeze for the other 67. Throughput stays close to the limit, but any job caught by the freeze takes several times longer. That's the p95 going from 20 ms to 90.

The second is the loss of throughput at 12 workers, and the CPU column explains it. The quota is charged in CPU time, per hyperthread. With 12 workers on 12 hyperthreads, every core is shared, so each job costs 34 ms of quota instead of 19. The container spends the same budget and gets half the work for it.

To check that explanation, I kept the quota and the 12 workers but pinned the container to six separate cores with `--cpuset-cpus=0-5`. The CPU time per job fell back to 19.6 ms and throughput returned to 100 jobs a second. The p95 stayed bad, at 178 ms, since the throttling was still there.

You can see throttling in production without any benchmark. The kernel counts it in the container's `cpu.stat`:

```bash
grep throttled /sys/fs/cgroup/cpu.stat
```

After the 12-worker run it said this:

```text
nr_throttled 551
throttled_usec 533793784
```

Read `throttled_usec`, the total time CPUs were held back, rather than `nr_throttled`. A pool of exactly two workers also hits the limit in most periods, because the parent process needs a little CPU too, but it loses very little time: 0.5 seconds in total over the same five trials, against 534.

---

### Asking Linux the Right Question

The fix is to take the smaller of the two limits. This module reads the affinity through `os` and the quota from the cgroup files:

```python
import math
import os
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
TOPOLOGY = "/sys/devices/system/cpu/cpu{}/topology/thread_siblings_list"


def quota_cpus() -> float:
    """Return the tightest cgroup v2 CPU quota, or infinity if none."""
    entry = Path("/proc/self/cgroup").read_text().splitlines()[-1]
    group = CGROUP / entry.split(":", 2)[2].lstrip("/")
    tightest = math.inf

    for folder in [group, *group.parents]:
        limit = folder / "cpu.max"

        if folder.is_relative_to(CGROUP) and limit.exists():
            quota, period = limit.read_text().split()

            if quota != "max":
                tightest = min(tightest, int(quota) / int(period))

    return tightest


def physical_cores() -> int:
    """Count the physical cores behind the CPUs this process may use."""
    cpus = os.sched_getaffinity(0)

    return len({Path(TOPOLOGY.format(cpu)).read_text() for cpu in cpus})


def pool_ceiling() -> int:
    """Return the largest worker count worth trying for CPU-bound jobs."""
    allowed = len(os.sched_getaffinity(0))

    return math.ceil(min(allowed, quota_cpus()))


if __name__ == "__main__":
    print(f"quota {quota_cpus()}, physical cores {physical_cores()}, "
          f"start at most {pool_ceiling()} workers")
```

A process sits in a tree of cgroups, and every ancestor's limit applies, so `quota_cpus` walks from the process's own group up to the root and keeps the smallest value. Inside a container, the tree usually looks like a single folder. On a host, the walk matters: it also finds a `CPUQuota=` set on a systemd service. I ran it in six situations:

```text
no limits            quota inf, physical cores 6, start at most 12 workers
--cpus=2             quota 2.0, physical cores 6, start at most 2 workers
--cpus=1.5           quota 1.5, physical cores 6, start at most 2 workers
--cpuset-cpus=0,6    quota inf, physical cores 1, start at most 2 workers
CPUQuota=250%        quota 2.5, physical cores 6, start at most 3 workers
taskset -c 0,6       quota inf, physical cores 1, start at most 2 workers
```

The function rounds up. With a quota of 1.5, two workers ran 78 jobs a second against 54 for one, but the p95 went from 19 ms to 47. Round up for a batch job, and down if someone is waiting for each answer. Go's runtime has read the cgroup limit since version 1.25, and it rounds up too.

The code is Linux-only and reads cgroup v2, which current distributions use. On macOS and Windows there's no quota to read, and `os.process_cpu_count()` is the best starting point.

If you can't change the code, Python 3.13 and later accept the number from outside. With `PYTHON_CPU_COUNT=2` in the environment, `os.cpu_count()` and `os.process_cpu_count()` both return 2, and a default process pool starts two workers. In Kubernetes, you can fill the variable from the limit itself:

```yaml
env:
  - name: PYTHON_CPU_COUNT
    valueFrom:
      resourceFieldRef:
        resource: limits.cpu
```

Kubernetes rounds the value up to a whole number. If the container has no limit, it passes the node's allocatable CPUs instead. On 3.12, the variable does nothing.

---

### Picking the Number

`pool_ceiling()` gives you an upper bound, not the answer. To get from one to the other:

- **Always pass `max_workers`.** The default depends on the Python version, the host and the container flags, so the same code starts a different pool on your laptop and in production.
- **Measure three sizes with your own job:** the physical core count, the ceiling, and one in between. If the CPU time per job jumps between the first and the last, hyperthreads aren't helping you.
- **Stop where the curve bends.** Seven percent more throughput for six more processes is rarely a good trade. Each one has its own interpreter, its own imports and its own memory.
- **Look at p95, not only throughput.** With a quota, jobs per second can look fine while single jobs take four times longer.
- **Test on the hardware you deploy to.** On most x86 cloud instances, one vCPU is one hyperthread, so a "4 vCPU" machine is usually two cores.

All of this is about CPU-bound processes. A thread pool that waits on the network is limited by the other side, not by your cores, and its size is a different question.

These numbers come from one machine that was otherwise mostly idle. On a busy node, the scheduler may put even two workers on the same core, so expect less than the best case here.

---

### Conclusion

`os.cpu_count()` counts the hyperthreads in the machine. Your pool runs on the CPUs it's allowed to use, inside the time it's allowed to spend, on cores it may have to share. Python 3.13 closed the first gap by respecting affinity. The quota is still yours to check, and it's the expensive one: in the container above, the default pool got about half the work out of the same CPU budget.

Read `cpu.max`, set `max_workers` yourself, and run your real job at three sizes before you commit to one. If you have a Python service behind a CPU limit today, start with `cpu.stat`. It has been counting all along.
