-- search_log: what people type into the dissertation and scholar search.
-- Anonymous on purpose: the query text, which search it was, how many results
-- it returned and when. No user id, no IP address, no session.
-- Written by utils/search_log.py (first page of a search only).
-- Retention: scripts/log_retention.py.
-- Rollback: migrations/rollback/029_search_log.down.sql
BEGIN;

CREATE TABLE IF NOT EXISTS search_log (
    id           BIGSERIAL PRIMARY KEY,
    kind         VARCHAR(20) NOT NULL CHECK (kind IN ('dissertation', 'olim')),
    query        VARCHAR(300) NOT NULL,
    result_count INTEGER NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_search_log_kind_created
    ON search_log (kind, created_at DESC);

COMMIT;
