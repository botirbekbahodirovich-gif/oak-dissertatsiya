-- 032_ai_request_log.sql
--
-- Per-request AI usage journal written by services/ai_client._log().
-- Until now the table was created lazily on the first AI call; it is now part
-- of the migration ledger like every other table. Idempotent.

CREATE TABLE IF NOT EXISTS ai_request_log (
    id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    feature TEXT NOT NULL,
    tier TEXT,
    provider TEXT NOT NULL,
    model TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    cost_usd NUMERIC(12, 6),
    latency_ms INTEGER,
    ok BOOLEAN NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS ai_request_log_created_idx
    ON ai_request_log (created_at DESC);
