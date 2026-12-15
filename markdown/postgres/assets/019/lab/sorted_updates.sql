\set d random(1, 30)
SELECT p[1] AS a, p[2] AS b, p[3] AS c, p[4] AS e, p[5] AS f FROM (SELECT (SELECT array_agg(x ORDER BY x) FROM unnest(parts) AS x) AS p FROM dish WHERE dish_id = :d) AS r \gset
BEGIN;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :a;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :b;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :c;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :e;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :f;
COMMIT;
