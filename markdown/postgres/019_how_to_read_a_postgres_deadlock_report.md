# How to Read a Postgres Deadlock Report

#### It prints the two queries that were waiting, not the ones that caused the wait. Retrying without finding those left 12% of my test orders on time; locking rows in one order, all of them

**By Tihomir Manushev**

*Dec 15, 2026 · 7 min read*

---

A delivery kitchen fires a burrito and a plate of nachos at the same moment, and one of the two orders fails with `deadlock detected`. The server log has the details: two processes, two transactions, two queries. Both queries are one-row updates that have run a million times, and neither looks wrong.

They aren't wrong, and they aren't the cause. A deadlock report prints the query each side was *waiting* in. The locks they were fighting over were taken earlier, by statements the report never mentions. Many teams stop there, wrap the transaction in a retry and move on.

On a test kitchen taking 50 orders per second, that retry worked until the first deadlock, then throughput fell to almost nothing and stayed there. Locking the same rows in one fixed order finished every order on time. Getting there starts with reading the report properly.

The numbers come from PostgreSQL 18.7 in Docker on a Ryzen 5 3600 with default `deadlock_timeout`. The reports look the same on 16, and I note where 19 differs.

---

### A deadlock you can reproduce

```sql
CREATE TABLE ingredient (
    ingredient_id integer PRIMARY KEY,
    name          text    NOT NULL UNIQUE,
    grams_left    integer NOT NULL
);

CREATE TABLE ingredient_use (
    use_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_no     bigint      NOT NULL,
    ingredient_id integer     NOT NULL REFERENCES ingredient,
    grams         integer     NOT NULL,
    used_at       timestamptz NOT NULL DEFAULT now()
);

INSERT INTO ingredient VALUES
    (1, 'tortilla', 50000), (2, 'chicken', 80000), (3, 'cheddar', 40000), (4, 'rice', 90000);
```

Firing a dish subtracts its ingredients from stock, one `UPDATE` each, in recipe order. A burrito takes chicken, then cheddar. Nachos take cheddar, then chicken. In two `psql` sessions, run the steps in the numbered order:

```sql
-- session 1: burrito
BEGIN;
UPDATE ingredient SET grams_left = grams_left - 150 WHERE ingredient_id = 2;  -- step 1
UPDATE ingredient SET grams_left = grams_left - 40  WHERE ingredient_id = 3;  -- step 3, waits

-- session 2: nachos
BEGIN;
UPDATE ingredient SET grams_left = grams_left - 90  WHERE ingredient_id = 3;  -- step 2
UPDATE ingredient SET grams_left = grams_left - 60  WHERE ingredient_id = 2;  -- step 4, waits
```

Each session holds the row the other needs. An `UPDATE` keeps its row lock until the transaction ends, so neither can finish. Postgres doesn't look for cycles on every wait, because the check is expensive. A session that has waited for `deadlock_timeout`, one second by default, runs the check, and if it finds a cycle it cancels its own transaction. The victim is usually whoever's timer fires first, not whoever is at fault.

---

### Reading the report

This is the server log, with the timestamps trimmed:

```text
[110] app=burrito ERROR:  deadlock detected
[110] app=burrito DETAIL:  Process 110 waits for ShareLock on transaction 755; blocked by process 111.
    Process 111 waits for ShareLock on transaction 754; blocked by process 110.
    Process 110: UPDATE ingredient SET grams_left = grams_left - 40 WHERE ingredient_id = 3
    Process 111: UPDATE ingredient SET grams_left = grams_left - 60 WHERE ingredient_id = 2
[110] app=burrito HINT:  See server log for query details.
[110] app=burrito CONTEXT:  while updating tuple (0,3) in relation "ingredient"
```

**Process 110 is the victim.** Its pid is in the log prefix, and it's the one that got the error. Process 111 carried on and committed.

**`ShareLock on transaction 755` means a row lock.** Postgres stores row locks in the rows themselves, so a session that needs a locked row waits for the transaction holding it to end. It's the most common line in these reports and has nothing to do with `FOR SHARE`.

**The two queries are what each side was waiting to do.** Turn them around: 110 was stuck on cheddar because 111 already held cheddar, and 111 was stuck on chicken because 110 held chicken. So 110 locked chicken and then asked for cheddar, while 111 did the opposite. The bug is that order, and steps 1 and 2, which set it, appear nowhere in the report.

That gives you a method. For each process, find the transaction in your code that runs the printed query, and read *upwards* from it until you reach the statement that locked the row the other side wanted.

The client gets less. The error your application logs has the process numbers and the tuple, but no queries, only the hint to see the server log.

---

### When both queries are identical

That report was easy because I typed literal values. A driver that sends bound parameters produces this:

```text
    Process 114: UPDATE ingredient SET grams_left = grams_left - $1 WHERE ingredient_id = $2
    Process 115: UPDATE ingredient SET grams_left = grams_left - $1 WHERE ingredient_id = $2
```

Same text, no values, and no clue which code path either one came from. Two cheap changes fix most of it. Append a comment naming the code path to the SQL, and have Postgres log the parameters of failed statements:

```sql
ALTER SYSTEM SET log_parameter_max_length_on_error = 64;
ALTER SYSTEM SET log_line_prefix = '%m [%p] app=%a ';
SELECT pg_reload_conf();
```

The comments show up for both processes, and the victim's values appear in its `CONTEXT`:

```text
    Process 117: UPDATE ingredient SET ... WHERE ingredient_id = $2 /* fire_burrito */
    Process 118: UPDATE ingredient SET ... WHERE ingredient_id = $2 /* fire_nachos */
CONTEXT:  while updating tuple (0,3) in relation "ingredient"
    unnamed portal with parameters: $1 = '40', $2 = '3'
```

You never get the survivor's values, but you can often get its rows. The obvious lookup, `WHERE ctid = '(0,3)'`, returned nothing in my lab, because the survivor had updated that row and moved it. Its transaction id is in the report, though, and every row version records the transaction that wrote it:

```sql
SELECT ctid, xmin, ingredient_id, name FROM ingredient WHERE xmin = '755';
```

```text
 ctid  | xmin | ingredient_id |  name
-------+------+---------------+---------
 (0,6) |  755 |             3 | cheddar
 (0,7) |  755 |             2 | chicken
```

Those are both rows the survivor changed, including the one from the missing statement. It's a sequential scan, it finds only rows that were written rather than just locked, and it stops working once the rows are updated again, so run it soon.

---

### The other shapes

I forced the other common deadlocks, and each one has its own signature:

```text
while updating tuple (0,3) in relation "ingredient"
    an UPDATE wants a row the other side holds

while locking tuple (0,3) in relation "ingredient"
    SELECT ... FOR UPDATE, or a foreign key check

while inserting index tuple (0,7) in relation "ingredient_name_key"
    both sides inserted the same unique values, in opposite order

waits for ExclusiveLock on tuple (0,3) of relation 16667 of database 5
    a third session, queued behind others for the same row

waits for AccessExclusiveLock on relation 16633 of database 5
    DDL on a table both sides had already read
```

Longer cycles print more processes; one report from my benchmark listed six. Read them as a ring, one hop at a time. When you get a relation number, `SELECT 16633::regclass` in that database gives the table name. The shape that confuses people most is the second one.

---

### The foreign key nobody suspects

Suppose the kitchen logs the usage first and then checks the stock:

```sql
BEGIN;
INSERT INTO ingredient_use (ticket_no, ingredient_id, grams) VALUES (501, 3, 40);
SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR UPDATE;
```

Run that from two tickets at once and both processes report the same query on the same row:

```text
    Process 120: SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR UPDATE
    Process 121: SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR UPDATE
```

Two sessions after one row should queue, not deadlock. The missing statement is the `INSERT`. Its foreign key check locks the parent row with `FOR KEY SHARE`, so that nobody deletes it, and many transactions can hold that lock at once. Both tickets got it. Then each asked for `FOR UPDATE`, which conflicts with the other's share.

`FOR UPDATE` means "I may delete this row or change its key". Subtracting grams does neither, and the weaker lock is compatible with foreign key checks:

```sql
SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR NO KEY UPDATE;
```

With that one change, the same two sessions both committed. A plain `UPDATE` of non-key columns already takes this lock. ORMs tend to pick the strong one: Django's `select_for_update()` emits `FOR UPDATE` unless you pass `no_key=True`.

When the foreign key check itself is the one waiting, Postgres 18 prints its internal query, `SELECT 1 FROM ONLY "public"."ingredient" x ... FOR KEY SHARE OF x`. Postgres 19.0 no longer does. The clue left is a mismatch: the query inserts into `ingredient_use`, but the context says `while locking tuple ... in relation "ingredient"`.

---

### Why a blind retry isn't a fix

A retry hides the error, not the second it took to detect. While the victim waits out `deadlock_timeout`, both transactions keep their locks, and every order that needs those rows queues behind them.

To measure that, I sent the same random arrivals to three versions of the transaction: 30 dishes of 5 ingredients each, drawn from 40 ingredients, with 16 workers. This is the share of orders committed within a second of arriving, in three 60-second rounds:

```text
                      20 orders/s        50 orders/s       200 orders/s
blind retry       100 / 100 / 100 %    3 / 12 / 35 %     2 / 0.2 / 9 %
retry + backoff   100 /   9 / 100 %    3 / 12 / 65 %     2 /  4 / 13 %
lock in order     100 / 100 / 100 %  100 / 100 / 100 %  100 / 100 / 100 %
```

It doesn't degrade gradually. These are orders completed per second in the third round at 50 per second with blind retry, from second 18:

```text
47 54 48 7 9 4 2 1 1 1 1 0
```

For 21 seconds everything was normal. Then one deadlock held its locks for a second, about 50 new orders piled up behind it, all 16 workers were suddenly busy with the same few rows, and they deadlocked with each other. It never recovered. Random backoff only delayed the collapse in some rounds, because the crowd comes from new orders, not from the retries. At 20 orders per second, five of six retry rounds never hit a deadlock and the sixth collapsed, which is how this passes a load test.

Contention decides how likely it is. With 400 ingredients instead of 40, a `pgbench` version of the test ran at over 8,000 orders per second without one deadlock.

---

### The fix: one order, then a retry

Lock every row up front, in an order all code paths share. The primary key is the usual choice:

```python
import random
import time

import psycopg
from psycopg import errors

LOCK_ROWS = """
    SELECT ingredient_id
    FROM ingredient
    WHERE ingredient_id = ANY(%(ids)s)
    ORDER BY ingredient_id
    FOR NO KEY UPDATE
"""
TAKE_GRAMS = """
    UPDATE ingredient AS i
    SET grams_left = i.grams_left - part.grams
    FROM unnest(%(ids)s::int[], %(grams)s::int[]) AS part(id, grams)
    WHERE i.ingredient_id = part.id
"""


def fire_dish(conn: psycopg.Connection, recipe: dict[int, int], attempts: int = 4) -> int:
    """Take a dish's grams out of stock; return how many attempts it needed."""
    amounts = {"ids": list(recipe), "grams": list(recipe.values())}

    for attempt in range(1, attempts + 1):
        try:
            with conn.transaction():
                conn.execute(LOCK_ROWS, amounts)
                conn.execute(TAKE_GRAMS, amounts)

            return attempt
        except errors.DeadlockDetected:
            if attempt == attempts:
                raise

            time.sleep(random.uniform(0, 0.05 * 2 ** attempt))

    raise ValueError("attempts must be at least 1")
```

`LOCK_ROWS` sorts before it locks, so a burrito and a plate of nachos both start with chicken, and the second one queues. The separate `SELECT` matters, because a bulk `UPDATE` locks rows in whatever order its plan visits them. With the rows already locked, `TAKE_GRAMS` can visit them in any order. Firing 400 mixed dishes from 8 threads took exactly 400 attempts.

The retry stays, for the code path you forgot: a migration, an admin script, a trigger. It repeats the whole transaction, waits a random moment so the same two don't collide again, and gives up after four attempts.

It needs a connection in autocommit mode. Inside an already open transaction, `conn.transaction()` is only a savepoint, and rolling back to it keeps every lock taken before it. I tested that too: four attempts, four deadlocks, then failure.

---

### What this doesn't solve

Ordering works only if every path follows the same order, across tables as well as rows, and Postgres can't enforce that. Locking up front also holds locks a little longer. The extra `SELECT` raised the median order from 1.6 ms to 1.8 ms in my test. And if thousands of transactions need the same row, they'll queue politely instead of deadlocking, which is better but still a queue.

To find out whether you have the problem, read the counter:

```sql
SELECT datname, deadlocks, stats_reset FROM pg_stat_database WHERE datname = current_database();
```

It counts every deadlock since the last reset, including those a retry hid from your error tracker. Alert when it grows. Turning on `log_lock_waits` logs any wait longer than `deadlock_timeout`, which catches the near misses. It's off by default in Postgres 18 and on in 19.

---

### Conclusion

A deadlock report tells you who was waiting and for what. Swap the two sides and you know what each one held, then read your code upwards from the printed query to find the statement that took it. Tag your SQL with comments and log parameters on error now, because you can't add them to a report you already have.

Then fix the order: lock the rows first, sorted by key, with `FOR NO KEY UPDATE` when you aren't deleting them. Keep the retry as a safety net around the whole transaction, and watch the `deadlocks` counter, because a retry that works is also a retry that hides the bug.
