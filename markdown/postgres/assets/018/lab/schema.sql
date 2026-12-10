-- One row per parcel: a bigint key and the whole document as JSONB.
-- The secondary index is the Postgres twin of Mongo's {customer: 1, created_at: -1}.
CREATE TABLE parcel (
    id  bigint PRIMARY KEY,
    doc jsonb  NOT NULL
);

CREATE INDEX parcel_customer_recent
    ON parcel (((doc->>'customer')::int), (doc->>'created_at') DESC);
