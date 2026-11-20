-- Rollback of 029_search_log.sql. Run by hand; the logged queries are lost.
BEGIN;
DROP TABLE IF EXISTS search_log;
COMMIT;
