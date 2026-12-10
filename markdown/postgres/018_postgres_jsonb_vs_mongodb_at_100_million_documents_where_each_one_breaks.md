# Postgres JSONB vs. MongoDB at 100 Million Documents: Where Each One Breaks

#### MongoDB stored 100 million parcels in 29 GB, Postgres needed 97 GB. Postgres still answered the reads faster, once one missing statistics object stopped a 43-minute sort

**By Tihomir Manushev**

*Dec 10, 2026 · 9 min read*

---

Most SQL-versus-NoSQL benchmarks are decided before the first query runs: one database gets tuned memory and the other gets defaults, or only one waits for the disk before acknowledging a write. So I built one with no edge for either side: the same 100 million documents, the same indexes, 4 GB of memory and two CPU cores each, and durable writes on both.

The documents are a parcel carrier's shipments: nested addresses, an array of scan events, sometimes a customs block. At 1 million documents both databases fit in memory. At 100 million, the Postgres table is 24 times larger than its memory, and that's where the differences show.

The short version: MongoDB stores the data in under a third of the space and writes 24 times less log. Postgres answers lookups faster and with a steadier tail, and it scans faster too, once it has a statistics object nobody creates by default. Without that object, one `GROUP BY` took 43 minutes.

---

### The Setup

Both databases ran in Docker on one machine, a Ryzen 5 3600 with a Samsung 980 NVMe drive, one database at a time:

```bash
# PostgreSQL 18.7
docker run -d --name lab018-pg --cpuset-cpus 0,1,6,7 --memory 4g --memory-swap 4g \
  --shm-size 1g -e POSTGRES_PASSWORD=lab -p 55418:5432 \
  -v lab018-pgdata:/var/lib/postgresql postgres:18.7 \
  -c shared_buffers=1GB -c effective_cache_size=3GB \
  -c maintenance_work_mem=256MB -c max_wal_size=4GB

# MongoDB 9.0.9, a single-node replica set like a production deployment
docker run -d --name lab018-mongo --cpuset-cpus 0,1,6,7 --memory 4g --memory-swap 4g \
  -p 27418:27017 -v lab018-mongodata:/data/db mongo:9.0.9 \
  --replSet rs0 --bind_ip_all --wiredTigerCacheSizeGB 1.5
```

`--cpuset-cpus 0,1,6,7` pins each container to the same two physical cores and their hyperthreads; a `--cpus` quota would throttle in bursts that show up as p99 spikes. Setting `--memory-swap` equal to `--memory` means no swap. On cgroup v2 the page cache counts against the container's limit, so 4 GB is the whole budget, including the OS cache Postgres relies on.

Inside that budget each database follows its vendor's guidance. Postgres gets the usual quarter of memory for `shared_buffers`. MongoDB's documentation warns that WiredTiger may not notice a container's limit, so its cache is set to 1.5 GB, what its own formula gives for 4 GB. Postgres commits with `synchronous_commit = on`; MongoDB writes use `w: 1, j: true`, acknowledged only after the journal flush.

The schemas are twins:

```sql
CREATE TABLE parcel (
    id  bigint PRIMARY KEY,
    doc jsonb  NOT NULL
);

CREATE INDEX parcel_customer_recent
    ON parcel (((doc->>'customer')::int), (doc->>'created_at') DESC);
```

```javascript
db.parcel.createIndex({ customer: 1, created_at: -1 }, { name: "parcel_customer_recent" });
```

The Postgres index is built on expressions over the document, so the `::int` cast has to appear the same way in every query, or the planner won't use the index. A Python script generated the documents once, about 660 bytes of JSON each, writing every chunk as text for `COPY` and as BSON with real dates for MongoDB. Four writers loaded each million, with `COPY` on one side and `insert_many` in batches of 10,000 on the other. Both indexes existed before the first row arrived.

---

### Loading: Two Very Different Logs

```text
docs loaded        Postgres     MongoDB     (docs/s, 4 writers)
1M                  99,154      151,906
11M                 40,723       56,366
21M                 13,943       17,985
41M                 10,052       14,613
61M                 10,882        9,673
81M                  6,877        8,108
91M                  6,634        7,393
0 -> 100M          9,249 s      8,266 s

last 90M docs:
WAL / journal       453 GB      18.7 GB
written to disk   1,095 GB       831 GB
```

Both databases slow down sharply after about 15 million documents. At that point the customer index no longer fits in memory, and since customers arrive in random order, every insert lands on a random leaf page that has to be read from disk first. MongoDB finished 11% sooner.

The logs are the surprise. Postgres wrote 453 GB of WAL for 90 million documents. After each checkpoint, the first change to any page writes an image of the whole 8 KB page to the WAL (`full_page_writes`, on by default). Random inserts into a 6 GB index make almost every change a first change. At 73 million documents the WAL was 302 GB and held 36.5 million page images; at up to 8 KB each, they were nearly all of it.

WiredTiger never overwrites a page in place, so it has no torn pages to protect against and its journal only records the operations. But its checkpoints write a fresh copy of every dirty page, and the drive still received 831 GB. A journal 24 times smaller came with total disk writes only 24% smaller.

---

### 97 GB Versus 29 GB

```text
docs     Postgres total    MongoDB total    MongoDB data before compression
1M           975 MB            292 MB            603 MB
10M        9,932 MB          3,151 MB          6,051 MB
100M      97,489 MB         28,812 MB         60,339 MB
```

JSONB is not compact. It stores the parsed document along with offsets that let Postgres find keys without reparsing, and the average parcel takes 837 bytes as JSONB against 714 bytes as JSON text. Postgres only compresses values larger than about 2 kB (the TOAST threshold), and these documents never get close, so all 100 million are stored uncompressed. WiredTiger compresses every 32 KB leaf page with snappy, which turned 60 GB of BSON into 23 GB.

That difference decides what fits in memory. At 10 million documents MongoDB's 3.2 GB still nearly fit under the 4 GB cap, while Postgres's 9.9 GB was two and a half times over it.

---

### Reads: The Bill for Compression

The `recent` test asks for a customer's 20 newest parcels:

```sql
SELECT doc FROM parcel
WHERE (doc->>'customer')::int = 777
ORDER BY doc->>'created_at' DESC
LIMIT 20;
```

```javascript
db.parcel.find({ customer: 777 }).sort({ created_at: -1 }).limit(20);
```

Both run as an index scan plus 20 document fetches. Here is the Postgres plan at 100 million documents:

```text
Limit (actual time=0.424..3.041 rows=20.00 loops=1)
  Buffers: shared hit=3 read=21
  ->  Index Scan using parcel_customer_recent on parcel (actual time=0.423..3.038 rows=20.00 loops=1)
        Index Cond: (((doc ->> 'customer'::text))::integer = 777)
Execution Time: 3.058 ms
```

Twenty-one buffers read: a few index pages and one heap page per parcel, because a customer's parcels arrived months apart. MongoDB's plan has the same shape: `IXSCAN`, then `FETCH`, 20 documents examined. Six clients ran each query for 30 seconds, three times; these are the medians:

```text
100M docs, 6 clients       Postgres            MongoDB
point lookup by id         10,927/s            8,644/s
  p50 / p99                0.53 / 1.02 ms      0.67 / 1.28 ms
  disk read per lookup     15 KB               40 KB
  server CPU per lookup    116 µs              238 µs
customer's newest 20       1,420/s             1,104/s
  p50 / p99                4.19 / 6.29 ms      5.26 / 8.61 ms
  disk read per query      164 KB              536 KB
  server CPU per query     682 µs              1,985 µs
```

MongoDB's data is a third of the size, yet it reads almost three times as many bytes per lookup. A document lives in a compressed leaf page of up to 32 KB that is read and decompressed whole, while Postgres reads only the 8 KB page holding the row. For random reads you pay for the whole block, in I/O and again in CPU.

At 1 million documents, fully cached, Postgres also used less server CPU: 59 µs against 70 µs per point lookup, 57 µs against 103 µs for the newest 20. I don't quote throughput at that size: the Python clients were the bottleneck there, and pymongo used about 1.8 times the client CPU per call that psycopg did.

---

### Updates: A Tie With a Very Different Tail

The update test marks a parcel in transit and appends a scan event to its nested array:

```sql
UPDATE parcel
SET doc = jsonb_set(doc, '{events}',
                    (doc->'events') || jsonb_build_object(
                        'at', '2026-12-01T00:00:00.000Z', 'code', 'HUB_IN', 'hub', 'HUB-042'))
          || '{"status": "in_transit"}'
WHERE id = 48151623;
```

```javascript
db.parcel.updateOne(
  { _id: 48151623 },
  { $set: { status: "in_transit" },
    $push: { events: { at: ISODate("2026-12-01T00:00:00Z"), code: "HUB_IN", hub: "HUB-042" } } }
);
```

`jsonb_set` rebuilds the events array, `||` merges in the new status, and Postgres writes a new version of the row. MongoDB changes the two fields in its cache.

```text
100M docs, 6 clients       Postgres            MongoDB
updates/s                  690                 656
p50 / p99                  8.62 / 15.0 ms      7.16 / 65.8 ms
log bytes per update       18,761 (WAL)        561 (journal)
disk written per update    25.5 KB             31.0 KB
HOT updates                0%                  -
```

Postgres can skip index maintenance on an update when no indexed column changes, a **HOT (heap-only tuple) update**. Here that happened 0% of the time, at every size. Both indexes are built on expressions over `doc`, so any change anywhere in `doc` counts as changing an indexed column. Every update inserts fresh entries into both indexes, even though the customer and timestamp never changed. Those entries land on random pages, often their first change since the last checkpoint, which is why each update logged about 18 KB of WAL, the size of two page images.

Throughput still came out level, because both databases spend most of their time waiting on the disk. The difference is in the tail: MongoDB's p99 reached 66–69 ms in two of the three reps. At 10 million documents, before Postgres's indexes outgrew memory, MongoDB was clearly ahead: 873 updates per second against 603.

If your documents change often, move the frequently changing fields into ordinary columns outside the indexed document. Updates that touch only those columns can be HOT again, provided the page has room for the new row version.

---

### The Full Scan and the 43-Minute Trap

The last test aggregates over every parcel: count and average weight for each of the four service levels.

```sql
SELECT doc->>'service', count(*), round(avg((doc->>'weight_g')::int))
FROM parcel
GROUP BY 1
ORDER BY 1;
```

The first run at 100 million documents took 2,607 seconds and read 473 GB from disk for an 88 GB table. The plan shows why:

```text
GroupAggregate  (rows=100026535)
  ->  Gather Merge
        Workers Planned: 2
        ->  Sort
              Sort Key: ((doc ->> 'service'::text))
              ->  Parallel Seq Scan on parcel
```

`ANALYZE` keeps statistics per column, and `doc` is one column. Knowing nothing about a key inside it, the planner estimated one group per row: 100 million groups, too many to hash in memory. So it sorted every document, 870 bytes wide, through temp files. The real number of groups is four.

```sql
CREATE STATISTICS parcel_service_stats ON (doc->>'service') FROM parcel;
ANALYZE parcel;
```

Expression statistics (Postgres 14+) give `ANALYZE` something to sample; on this table it took two seconds. Now the planner expects 4 groups, and each parallel worker hashes its share into four buckets:

```text
Finalize GroupAggregate  (rows=4)
  ->  Gather Merge
        Workers Planned: 2
        ->  Sort
              ->  Partial HashAggregate  (rows=4)
                    ->  Parallel Seq Scan on parcel
```

The same query then took 72.8 seconds, one pass over 87.6 GB. MongoDB needed 113.8 seconds while reading only 25 GB, because its aggregation ran on one core: 89 CPU-seconds in 114 seconds of wall time. Postgres split the scan across two workers and the leader, using 121 CPU-seconds in 73.

Any expression you index gets statistics automatically. An expression you only group or filter by gets none, and on a JSONB column most of the interesting fields are expressions.

---

### Where Each One Breaks

MongoDB's advantage is size. Its data is a third as large, which decides whether your working set fits in memory, and its log is 24 times smaller, which matters for replication and backups. It also loaded 11% faster and had the faster median update. It falls behind on random reads, where each lookup pays for a whole compressed block, and its update tail grows during checkpoints.

Postgres's advantage is reads. Lookups touched fewer bytes and less CPU, its update p99 was four times tighter, and its scans run in parallel. Its weak spots are specific to JSONB: every field you group or filter by needs an index or a statistics object, and every update rewrites the whole document and every index on it.

This was one machine with a consumer drive, Python clients, synthetic documents and one schema. It didn't test sharding, MongoDB's answer when one machine runs out, or what Postgres offers beside the document: joins, constraints and transactions across tables.

---

### Conclusion

Neither database won outright at 100 million documents. MongoDB turned 60 GB of documents into 29 GB and wrote a fraction of the log; Postgres stored them uncompressed and still answered every read faster. The biggest gap I measured was between Postgres with and without one `CREATE STATISTICS` statement: 2,607 seconds against 72.8.

If you store documents in JSONB, treat every field you query as a column you must describe to the planner: index the ones you filter on, add statistics for the ones you group by, and keep frequently updated fields out of the indexed document. If your data is mostly read sequentially and disk is the constraint, MongoDB's compression is a real advantage, not a benchmark artifact.
