# Lab — 013, design webhook delivery for 10,000 customers

No Docker: one aiohttp server plays 200 customer endpoints, one asyncio process delivers.
Python 3.12.3, `aiohttp==3.14.5`. Ryzen 5 3600, 32 GB, Ubuntu (Linux 7.0).

```bash
pip install "aiohttp==3.14.5"
python3 fleet.py &          # customer endpoints on 127.0.0.1:58613
./runall.sh                 # every run below, about 40 minutes
```

## The workload

`deliver.py` replays one seeded schedule in every mode: 75 orders a second for 60 s, four
events per order (300 ms apart on average), 18,184 events, 200 customers. Customer 0 gets
3% of orders and is **slow** (answers in 6–14 s; the sender's timeout is 10 s). Customer 1
gets 5% and is **flaky** (500 on 30% of requests). Customer 2 is **big** (15% of orders).
The other 197 share the rest and answer in 20–80 ms. 50 workers; retries after 1, 2, 4, 8,
16 s with ±20% jitter; after six attempts an event is dead-lettered.

Latency is creation to 2xx, measured by the sender. Out-of-order and duplicate counts are
measured by the receiver (`fleet.py`): an event is out of order when a later event of the
same order already arrived. Each run tags its requests with a token so stragglers from an
earlier run (slow handlers finish after the sender gave up) are not counted. After the 60 s
feed the sender drains for up to 120 s. Worker occupancy is sampled every 0.5 s during the
feed only.

## Experiments

| Experiment | Command | Output |
| --- | --- | --- |
| Shared queue, no slow customer | `python3 deliver.py shared --slow 0` | `output-shared-noslow.txt` |
| Shared queue, one slow customer | `python3 deliver.py shared` (x3) | `output-shared-1..3.txt` |
| Lane per customer, cap 8, round robin | `python3 deliver.py capped` (x3) | `output-capped-1..3.txt` |
| Same, one event at a time per order | `python3 deliver.py per-order` (x3) | `output-per-order-1..3.txt` |
| Same, one event at a time per customer | `python3 deliver.py per-customer` (x3) | `output-per-customer-1..3.txt` |
| Lanes, cap 8, six slow customers | `python3 deliver.py capped --slow 6` | `output-capped-6slow.txt` |
| One order, first attempt of created fails | `python3 scene.py capped`, `scene.py per-order` | `output-scene-*.txt` |

`scene.py` runs its own endpoint on port 58614 and needs no fleet.

## Results (three runs each)

| Mode | Healthy p99 | Workers on slow customer | Flaky out of order (of 956) | Healthy out of order (of 13,852) | Flaky p50 |
| --- | --- | --- | --- | --- | --- |
| shared, no slow customer | 86 ms | 0 | 189 | 319 | 65 ms |
| shared | 90.4–92.1 s | 42.3–43.0 of 50 | 122–149 | 158–179 | 47–50 s |
| capped | 81 ms | 7.9 | 176–211 | 312–339 | 63–66 ms |
| per-order | 124–128 ms | 7.9 | 0 | 0 | 678–893 ms |
| per-customer | 145–148 ms | 0.9–1.0 | 0 | 0 | 106–143 s (213–275 delivered) |
| capped, six slow | 29.9 s | 39.3 of 50 | 199 | 24 | 62.9 s |

Per-customer: the big customer's p99 was 78.6–80.7 s. Shared with a slow customer: 221–225
duplicate deliveries to it (its server finished after the sender's timeout).

The article shows `post`, `shared_worker`, `FairScheduler` and `fair_worker` without the
`Stats` argument the lab threads through them for measurement; the scheduling logic is the
same code.
