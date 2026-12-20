CREATE TABLE scan_events (id bigint PRIMARY KEY, pod text);
INSERT INTO scan_events SELECT DISTINCT ON (id) id, proc FROM issued WHERE proc = 'pod-a';
INSERT INTO scan_events SELECT DISTINCT ON (id) id, proc FROM issued WHERE proc = 'pod-b';
DROP TABLE scan_events;
