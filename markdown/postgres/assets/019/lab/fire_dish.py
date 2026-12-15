"""The fix: lock every row first, in key order, and retry the whole transaction if 40P01 still happens."""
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
