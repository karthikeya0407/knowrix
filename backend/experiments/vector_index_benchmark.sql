-- Vector index benchmark (Backend Phase 7; results in docs/PERFORMANCE_REPORT.md).
--
-- 20,000 vectors of 384 dimensions built from 1,000 random topic centres plus noise as large
-- as the centres' spread, 50 query vectors drawn the same way. Measures index build time and
-- size, per-query latency inside PostgreSQL, and recall@10 against exact search, for HNSW and
-- IVFFlat. Creates its own tables and drops them at the end.
--
-- Run it in the scratch database, never in the application's database (from Git Bash):
--   MSYS_NO_PATHCONV=1 docker cp backend/experiments/vector_index_benchmark.sql knowrix-postgres:/tmp/
--   MSYS_NO_PATHCONV=1 docker exec knowrix-postgres psql -U knowrix -d knowrix_scratch -q -f /tmp/vector_index_benchmark.sql
\set ON_ERROR_STOP on
SET client_min_messages = warning;
CREATE EXTENSION IF NOT EXISTS vector;
DROP TABLE IF EXISTS bench_vectors, bench_queries, bench_centres, bench_results;
SELECT setseed(0.42);
CREATE TABLE bench_centres AS
  SELECT c AS id, (SELECT array_agg(random() - 0.5) FROM generate_series(1, 384) d WHERE c > 0) AS a
  FROM generate_series(1, 1000) c;
CREATE TABLE bench_vectors (id int PRIMARY KEY, v vector(384));
INSERT INTO bench_vectors
  SELECT g, (SELECT array_agg(x + 1.0 * (random() - 0.5)) FROM unnest(
      (SELECT a FROM bench_centres WHERE id = 1 + (g % 1000))) x WHERE g > 0)::vector
  FROM generate_series(1, 20000) g;
CREATE TABLE bench_queries AS
  SELECT g AS id, (SELECT array_agg(x + 1.0 * (random() - 0.5)) FROM unnest(
      (SELECT a FROM bench_centres WHERE id = 1 + ((g * 7) % 1000))) x WHERE g > 0)::vector(384) AS q
  FROM generate_series(1, 50) g;
CREATE TABLE bench_results (method text, query int, ms double precision, ids int[]);
ANALYZE bench_vectors;

CREATE OR REPLACE PROCEDURE bench_run(method text) LANGUAGE plpgsql AS $$
DECLARE r record; t0 timestamptz; found int[];
BEGIN
  FOR r IN SELECT id, q FROM bench_queries ORDER BY id LOOP
    t0 := clock_timestamp();
    SELECT array_agg(id) INTO found FROM (
      SELECT id FROM bench_vectors ORDER BY v <=> r.q LIMIT 10) s;
    INSERT INTO bench_results VALUES (method,  r.id,
      extract(epoch FROM clock_timestamp() - t0) * 1000, found);
  END LOOP;
END $$;

-- Exact search (no index).
CALL bench_run('exact');

\timing on
CREATE INDEX bench_hnsw ON bench_vectors USING hnsw (v vector_cosine_ops) WITH (m = 16, ef_construction = 64);
\timing off
SELECT pg_size_pretty(pg_relation_size('bench_hnsw')) AS hnsw_size;
SET hnsw.ef_search = 40;  CALL bench_run('hnsw ef_search=40');
SET hnsw.ef_search = 100; CALL bench_run('hnsw ef_search=100');
DROP INDEX bench_hnsw;

\timing on
CREATE INDEX bench_ivf ON bench_vectors USING ivfflat (v vector_cosine_ops) WITH (lists = 141);
\timing off
SELECT pg_size_pretty(pg_relation_size('bench_ivf')) AS ivfflat_size;
SET ivfflat.probes = 1;  CALL bench_run('ivfflat probes=1');
SET ivfflat.probes = 10; CALL bench_run('ivfflat probes=10');
DROP INDEX bench_ivf;

SELECT pg_size_pretty(pg_relation_size('bench_vectors')) AS table_size;
SELECT b.method,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY b.ms)::numeric, 2) AS p50_ms,
       round(percentile_cont(0.95) WITHIN GROUP (ORDER BY b.ms)::numeric, 2) AS p95_ms,
       round(avg((SELECT count(*) FROM unnest(b.ids) i WHERE i = ANY (e.ids)) / 10.0)::numeric, 3)
         AS recall_at_10
FROM bench_results b JOIN bench_results e ON e.method = 'exact' AND e.query = b.query
GROUP BY b.method ORDER BY min(b.ms);

DROP PROCEDURE bench_run;
DROP TABLE bench_vectors, bench_queries, bench_centres, bench_results;
