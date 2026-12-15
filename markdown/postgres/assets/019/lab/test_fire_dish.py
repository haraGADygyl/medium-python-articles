"""200 burritos against 200 nachos from 8 threads; then one forced deadlock to exercise the retry."""
import os
import pathlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

from fire_dish import fire_dish

DSN = f"host=127.0.0.1 port={os.environ.get('PORT', '55430')} user=postgres password=lab"
BURRITO, NACHOS = {2: 150, 3: 40}, {3: 90, 2: 60}
admin = psycopg.connect(DSN, autocommit=True)
admin.execute((pathlib.Path(__file__).parent / "schema.sql").read_text())


def cook(seat):
    with psycopg.connect(DSN, autocommit=True) as conn:
        return sum(fire_dish(conn, BURRITO if (seat + n) % 2 else NACHOS) for n in range(50))


with ThreadPoolExecutor(8) as pool:
    print("attempts for 400 dishes:", sum(pool.map(cook, range(8))))
print(admin.execute("SELECT name, grams_left FROM ingredient ORDER BY 1").fetchall())


def rogue():
    """Another code path that locks in the opposite order."""
    with psycopg.connect(DSN) as conn:
        conn.execute("SET deadlock_timeout = '10s'")  # so fire_dish is the victim
        conn.execute("UPDATE ingredient SET grams_left = grams_left - 1 WHERE ingredient_id = 3")
        time.sleep(0.5)
        conn.execute("UPDATE ingredient SET grams_left = grams_left - 1 WHERE ingredient_id = 2")


thread = threading.Thread(target=rogue)
thread.start()
time.sleep(0.2)
with psycopg.connect(DSN, autocommit=True) as conn:
    print("attempts against the rogue path:", fire_dish(conn, BURRITO))
thread.join()

# The trap: inside an open transaction, conn.transaction() is only a savepoint, so a retry keeps the
# locks taken before it. The other side never gives up (its deadlock_timeout is long): every attempt fails.
def stubborn():
    with psycopg.connect(DSN) as conn:
        conn.execute("SET deadlock_timeout = '60s'")
        conn.execute("UPDATE ingredient SET grams_left = grams_left - 1 WHERE ingredient_id = 2")
        time.sleep(0.5)
        conn.execute("UPDATE ingredient SET grams_left = grams_left - 1 WHERE ingredient_id = 3")


thread = threading.Thread(target=stubborn)
thread.start()
time.sleep(0.2)
counter = "SELECT deadlocks FROM pg_stat_database WHERE datname = 'postgres'"
before = admin.execute(counter).fetchone()[0]
with psycopg.connect(DSN) as conn:
    conn.execute("UPDATE ingredient SET grams_left = grams_left - 1 WHERE ingredient_id = 3")
    try:
        print("savepoint retry succeeded after", fire_dish(conn, BURRITO))
    except psycopg.Error as exc:
        print("savepoint retry gave up:", exc.sqlstate)
        conn.rollback()
thread.join()
time.sleep(1.5)
print("deadlocks it caused:", admin.execute(counter).fetchone()[0] - before)
