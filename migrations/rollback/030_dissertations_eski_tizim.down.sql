-- Rollback of 030_dissertations_eski_tizim.sql. Run by hand; the flag can be
-- rebuilt with scripts/backfill_eski_tizim.py.
BEGIN;
ALTER TABLE dissertations DROP COLUMN IF EXISTS eski_tizim;
COMMIT;
