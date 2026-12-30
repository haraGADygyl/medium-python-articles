"""Fails if LOCK_ROWS stops locking in key order, for example when its ORDER BY is removed.

The rows are stored with the higher id first, so the table's own order is the wrong one. A holder
locks row 2, then a dish that needs rows 2 and 3 has to wait. A dish that locks in key order waits
holding nothing, so row 3 is still free. One that doesn't has already taken row 3.

    python3 test_lock_order.py                      # exit code 0: locks in key order
    python3 test_lock_order.py --without-order-by   # exit code 1: shows that the test can fail
"""
import os
import pathlib
import sys
import threading
import time

import psycopg

import fire_dish

DSN = f"host=127.0.0.1 port={os.environ.get('PORT', '55430')} user=postgres password=lab"
SCHEMA = (pathlib.Path(__file__).parent / "schema.sql").read_text().split("INSERT INTO")[0]
ROUNDS = 10
WAITING = """
    SELECT count(*) FROM pg_stat_activity
    WHERE application_name = 'dish' AND wait_event_type = 'Lock'
"""
ROW_3_IF_FREE = """
    SELECT ingredient_id FROM ingredient
    WHERE ingredient_id = 3
    FOR NO KEY UPDATE SKIP LOCKED
"""


def cook() -> None:
    with psycopg.connect(DSN, autocommit=True, application_name="dish") as conn:
        conn.execute("SET enable_indexscan = off")  # an index scan could return key order by luck
        fire_dish.fire_dish(conn, {3: 40, 2: 150})


def waits_empty_handed() -> bool:
    """True if a dish that waits for row 2 has not locked row 3 yet."""
    with psycopg.connect(DSN, autocommit=True) as admin, psycopg.connect(DSN) as holder:
        admin.execute(SCHEMA)
        admin.execute("INSERT INTO ingredient VALUES (3, 'cheddar', 40000), (2, 'chicken', 80000)")
        holder.execute("SELECT 1 FROM ingredient WHERE ingredient_id = 2 FOR NO KEY UPDATE")
        dish = threading.Thread(target=cook)
        dish.start()

        try:
            deadline = time.monotonic() + 5

            while not admin.execute(WAITING).fetchone()[0]:
                if time.monotonic() > deadline:
                    raise RuntimeError("the dish never waited for row 2")

                time.sleep(0.02)

            return admin.execute(ROW_3_IF_FREE).fetchone() is not None
        finally:
            holder.rollback()  # lets the dish finish
            dish.join()


if "--without-order-by" in sys.argv:
    assert "ORDER BY ingredient_id" in fire_dish.LOCK_ROWS
    fire_dish.LOCK_ROWS = fire_dish.LOCK_ROWS.replace("ORDER BY ingredient_id", "")

passed = sum(waits_empty_handed() for _ in range(ROUNDS))
print(f"waited for row 2 without holding row 3: {passed} of {ROUNDS}")
sys.exit(passed != ROUNDS)
