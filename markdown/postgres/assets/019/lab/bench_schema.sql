-- :items ingredients, 30 dishes of 5 ingredients each, listed in recipe (random) order.
DROP TABLE IF EXISTS dish, pantry;
SELECT setseed(0.42);

CREATE TABLE pantry (
    ingredient_id integer PRIMARY KEY,
    grams_left    bigint  NOT NULL
) WITH (fillfactor = 50);
INSERT INTO pantry SELECT i, 1000000000 FROM generate_series(1, :items) AS i;

CREATE TABLE dish (
    dish_id integer PRIMARY KEY,
    parts   integer[] NOT NULL
);
INSERT INTO dish
SELECT d, (SELECT array_agg(i) FROM (SELECT i FROM generate_series(1, :items) AS i
                                     WHERE d > 0 ORDER BY random() LIMIT 5) AS pick)
FROM generate_series(1, 30) AS d;
VACUUM ANALYZE;
