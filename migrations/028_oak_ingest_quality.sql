-- OAK ingest quality (scraper.py). Additive only.
--
-- dissertations
--   first_seen_at    when our scraper first stored the row. `sana` stays the
--                    announcement date OAK publishes; this is our own clock.
--   sana_ishonchsiz  TRUE when `sana` is known not to be the real announcement
--                    date: the 195 announcements OAK bulk-loaded into its new
--                    site on 2026-11-12 (ids 1000000+) all carry that day.
--   name_key         utils.person_key(olim)
--   reg_key          utils.reg_number.reg_key(mavzu_raqami), e.g. "PhD/Ped10153"
--   related_id       an earlier row for the same person + registration number
--   relation_kind    'qayta_elon' (announced again on another date) or
--                    'dublikat' (same date). The row is kept, never dropped.
-- oak_ingest_review  rows the scraper could not decide on its own.
-- dissertation_sections  "Tadqiqotning maqsadi / ilmiy yangiligi / joriy
--                    qilinishi" from the announcement detail endpoint.
--
-- Data written here touches only the new columns:
--   first_seen_at = created_at for existing rows; sana_ishonchsiz for the 195.
-- name_key / reg_key of existing rows are filled by
--   scripts/backfill_ingest_keys.py (dry-run by default).
-- Rollback: migrations/rollback/028_oak_ingest_quality.down.sql
BEGIN;

ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS first_seen_at TIMESTAMPTZ;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS sana_ishonchsiz BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS name_key TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS reg_key TEXT;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS related_id INTEGER;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS relation_kind VARCHAR(20);

DO $$ BEGIN
    ALTER TABLE dissertations ADD CONSTRAINT dissertations_related_id_fkey
        FOREIGN KEY (related_id) REFERENCES dissertations (id) ON DELETE SET NULL;
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
DO $$ BEGIN
    ALTER TABLE dissertations ADD CONSTRAINT dissertations_relation_kind_check
        CHECK (relation_kind IS NULL OR relation_kind IN ('qayta_elon', 'dublikat'));
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE INDEX IF NOT EXISTS idx_dissertations_name_reg_key
    ON dissertations (name_key, reg_key)
    WHERE name_key IS NOT NULL AND reg_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS oak_ingest_review (
    id              BIGSERIAL PRIMARY KEY,
    dissertation_id INTEGER NOT NULL REFERENCES dissertations (id) ON DELETE CASCADE,
    reason          VARCHAR(30) NOT NULL
                        CHECK (reason IN ('daraja_zid', 'daraja_yoq', 'dublikat', 'qayta_elon')),
    related_id      INTEGER REFERENCES dissertations (id) ON DELETE SET NULL,
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    status          VARCHAR(16) NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'resolved', 'ignored')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at     TIMESTAMPTZ,
    resolved_by     TEXT,
    CONSTRAINT uq_oak_ingest_review UNIQUE (dissertation_id, reason)
);
CREATE INDEX IF NOT EXISTS idx_oak_ingest_review_status
    ON oak_ingest_review (status, created_at DESC);

CREATE TABLE IF NOT EXISTS dissertation_sections (
    dissertation_id INTEGER PRIMARY KEY REFERENCES dissertations (id) ON DELETE CASCADE,
    maqsad          TEXT,
    ilmiy_yangilik  TEXT,
    joriy_qilinish  TEXT,
    boshqa          JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_url      TEXT,
    fetched_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

UPDATE dissertations SET first_seen_at = created_at
 WHERE first_seen_at IS NULL AND created_at IS NOT NULL;

UPDATE dissertations SET sana_ishonchsiz = TRUE
 WHERE TRIM(sana) = '12.11.2026'
   AND oak_id::text ~ '^1[0-9]{6}$'
   AND NOT sana_ishonchsiz;

COMMIT;
