-- Rollback of 028_oak_ingest_quality.sql. Run by hand, after a backup:
-- it drops the review queue, the stored announcement sections and the
-- ingest key columns (all of them can be rebuilt from OAK).
BEGIN;
DROP TABLE IF EXISTS dissertation_sections;
DROP TABLE IF EXISTS oak_ingest_review;
DROP INDEX IF EXISTS idx_dissertations_name_reg_key;
ALTER TABLE dissertations DROP CONSTRAINT IF EXISTS dissertations_relation_kind_check;
ALTER TABLE dissertations DROP CONSTRAINT IF EXISTS dissertations_related_id_fkey;
ALTER TABLE dissertations DROP COLUMN IF EXISTS relation_kind;
ALTER TABLE dissertations DROP COLUMN IF EXISTS related_id;
ALTER TABLE dissertations DROP COLUMN IF EXISTS reg_key;
ALTER TABLE dissertations DROP COLUMN IF EXISTS name_key;
ALTER TABLE dissertations DROP COLUMN IF EXISTS sana_ishonchsiz;
ALTER TABLE dissertations DROP COLUMN IF EXISTS first_seen_at;
COMMIT;
