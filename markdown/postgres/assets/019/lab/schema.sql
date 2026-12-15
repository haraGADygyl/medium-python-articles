-- A delivery kitchen: every dish fired takes grams out of several ingredients.
DROP TABLE IF EXISTS ingredient_use, ingredient CASCADE;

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
