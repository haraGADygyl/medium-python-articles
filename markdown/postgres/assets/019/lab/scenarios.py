"""Reproduce each deadlock shape with two real sessions and print what the server logged.

    python3 scenarios.py              # all scenarios
    python3 scenarios.py two_dishes   # one of them
"""
import os
import pathlib
import subprocess
import sys
import threading
import time

import psycopg

PORT = os.environ.get("PORT", "55430")
NAME = os.environ.get("NAME", "pg-deadlock")
DSN = f"host=127.0.0.1 port={PORT} user=postgres password=lab dbname=postgres"
HERE = pathlib.Path(__file__).parent


def connect(app, **options):
    conn = psycopg.connect(DSN, application_name=app)
    for key, value in options.items():
        conn.execute(f"SET {key} = '{value}'")
    conn.commit()
    return conn


def reset():
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute((HERE / "schema.sql").read_text())


def run(name, left, right, *, setup=None, after=None, options=None):
    """left/right: lists of (sql, params). Statement i of both sessions runs before i+1 of either."""
    reset()
    if setup:
        with psycopg.connect(DSN, autocommit=True) as conn:
            conn.execute(setup)
    since = time.time()
    barrier = threading.Barrier(2)
    outcome = {}

    def session(app, steps, delay):
        conn = connect(app, **(options or {}))
        try:
            for number, (sql, params) in enumerate(steps):
                barrier.wait(timeout=20)
                time.sleep(delay)
                started = time.perf_counter()
                cur = conn.execute(sql, params)
                waited = (time.perf_counter() - started) * 1000
                outcome.setdefault(app, []).append(f"step {number + 1} ok {waited:.0f} ms")
            conn.commit()
            outcome[app].append("COMMIT")
        except psycopg.Error as exc:
            waited = (time.perf_counter() - started) * 1000
            outcome.setdefault(app, []).append(
                f"step {number + 1} {exc.sqlstate} {type(exc).__name__} after {waited:.0f} ms\n"
                f"    client sees: {str(exc)}")
            conn.rollback()
        finally:
            conn.close()

    threads = [threading.Thread(target=session, args=("burrito", left, 0.0)),
               threading.Thread(target=session, args=("nachos", right, 0.2))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    time.sleep(0.3)
    log = subprocess.run(["docker", "logs", "--since", f"{since:.3f}", NAME],
                         capture_output=True, text=True).stderr
    print(f"\n{'=' * 8} {name}")
    for app, lines in outcome.items():
        print(app, *lines, sep="\n  ")
    print("--- server log")
    print(log.strip())
    if after:
        with psycopg.connect(DSN, autocommit=True) as conn:
            for title, sql in after(log):
                print(f"--- {title}\n{sql}")
                try:
                    cur = conn.execute(sql)
                    print(*(cur.fetchall() if cur.description else [cur.statusmessage]), sep="\n")
                except psycopg.Error as exc:
                    print("ERROR", exc)


TAKE = "UPDATE ingredient SET grams_left = grams_left - {g} WHERE ingredient_id = {i}"


def take(grams, ingredient):
    return TAKE.format(g=grams, i=ingredient), None


def forensic(log):
    import re
    xids = re.findall(r"ShareLock on transaction (\d+)", log)
    yield "rows by ctid", "SELECT ctid, * FROM ingredient WHERE ctid = '(0,3)'"
    for xid in dict.fromkeys(xids):
        yield f"xmin = {xid}", f"SELECT ctid, xmin, * FROM ingredient WHERE xmin = '{xid}'"
    yield "ext", "CREATE EXTENSION IF NOT EXISTS pageinspect"
    yield "heap page", ("SELECT lp, t_xmin, t_xmax, t_ctid FROM "
                        "heap_page_items(get_raw_page('ingredient', 0))")


def two_dishes():
    run("two_dishes: literals, opposite order",
        [take(150, 2), take(40, 3)], [take(90, 3), take(60, 2)], after=forensic)


BOUND = "UPDATE ingredient SET grams_left = grams_left - %s WHERE ingredient_id = %s"


def bound_parameters():
    run("bound_parameters: what a driver sends",
        [(BOUND, (150, 2)), (BOUND, (40, 3))], [(BOUND, (90, 3)), (BOUND, (60, 2))])


def bound_tagged():
    left = BOUND + " /* fire_burrito */"
    right = BOUND + " /* fire_nachos */"
    run("bound_tagged: SQL comments + log_parameter_max_length_on_error",
        [(left, (150, 2)), (left, (40, 3))], [(right, (90, 3)), (right, (60, 2))],
        options={"log_parameter_max_length_on_error": "64"})


USE = "INSERT INTO ingredient_use (ticket_no, ingredient_id, grams) VALUES ({t}, 3, 40)"


def foreign_key_for_update():
    check = "SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR UPDATE"
    run("foreign_key_for_update: insert the child, then lock the parent",
        [(USE.format(t=501), None), (check, None)], [(USE.format(t=502), None), (check, None)])


def foreign_key_no_key_update():
    check = "SELECT grams_left FROM ingredient WHERE ingredient_id = 3 FOR NO KEY UPDATE"
    run("foreign_key_no_key_update: same transaction, weaker lock",
        [(USE.format(t=501), None), (check, None)], [(USE.format(t=502), None), (check, None)])


def foreign_key_cross():
    """Each session updates nothing but still waits on a parent row the other locked."""
    lock = "SELECT grams_left FROM ingredient WHERE ingredient_id = {} FOR UPDATE"
    use = "INSERT INTO ingredient_use (ticket_no, ingredient_id, grams) VALUES ({}, {}, 40)"
    run("foreign_key_cross: the FK check itself waits",
        [(lock.format(2), None), (use.format(501, 3), None)],
        [(lock.format(3), None), (use.format(502, 2), None)])


def unique_index():
    add = "INSERT INTO ingredient VALUES ({}, '{}', 1000)"
    run("unique_index: same new names, opposite order",
        [(add.format(10, "jalapeno"), None), (add.format(11, "guacamole"), None)],
        [(add.format(20, "guacamole"), None), (add.format(21, "jalapeno"), None)])


def ddl():
    read = "SELECT count(*) FROM ingredient"
    run("ddl: both read, then both alter",
        [(read, None), ("ALTER TABLE ingredient ADD COLUMN supplier text", None)],
        [(read, None), ("ALTER TABLE ingredient ADD COLUMN allergen text", None)])


SCENARIOS = [two_dishes, bound_parameters, bound_tagged, foreign_key_for_update,
             foreign_key_no_key_update, foreign_key_cross, unique_index, ddl]

if __name__ == "__main__":
    wanted = set(sys.argv[1:])
    for scenario in SCENARIOS:
        if not wanted or scenario.__name__ in wanted:
            scenario()
