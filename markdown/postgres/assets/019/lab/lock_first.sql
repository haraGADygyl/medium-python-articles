\set d random(1, 30)
SELECT p[1] AS a, p[2] AS b, p[3] AS c, p[4] AS e, p[5] AS f FROM (SELECT parts AS p FROM dish WHERE dish_id = :d) AS r \gset
BEGIN;
SELECT grams_left FROM pantry WHERE ingredient_id IN (:a, :b, :c, :e, :f) ORDER BY ingredient_id FOR NO KEY UPDATE;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :a;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :b;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :c;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :e;
UPDATE pantry SET grams_left = grams_left - 25 WHERE ingredient_id = :f;
COMMIT;
