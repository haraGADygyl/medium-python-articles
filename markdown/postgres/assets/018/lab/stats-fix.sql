-- Postgres keeps no statistics on values inside a JSONB column. Without them the planner
-- assumes GROUP BY doc->>'service' produces one group per row and sorts the whole table.
-- An expression statistics object (PG 14+) gives ANALYZE something to sample.
EXPLAIN SELECT doc->>'service', count(*), round(avg((doc->>'weight_g')::int))
FROM parcel GROUP BY 1 ORDER BY 1;

CREATE STATISTICS parcel_service_stats ON (doc->>'service') FROM parcel;
\timing on
ANALYZE parcel;
\timing off

EXPLAIN SELECT doc->>'service', count(*), round(avg((doc->>'weight_g')::int))
FROM parcel GROUP BY 1 ORDER BY 1;
