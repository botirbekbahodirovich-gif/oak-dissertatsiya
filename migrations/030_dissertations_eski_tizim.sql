-- dissertations.eski_tizim: the single-stage doctorate announced before the
-- PhD/DSc system ("…нинг докторлик диссертацияси ҳимояси ҳақида эълон",
-- 2015–2016; the registration number has no degree: "В2016.2.Т659").
-- These rows are stored with daraja = 'DSc'; the flag lets statistics show
-- them apart from two-stage DSc defences.
--
-- New rows: set by scraper.py from the title (utils/oak_degree.py).
-- Existing rows: the title is not stored, so they are flagged by
--   scripts/backfill_eski_tizim.py  (dry-run by default; reads the oak_id
--   list in data/oak_eski_tizim_ids.txt, built from the OAK titles).
-- Additive: one column, no data is changed here.
-- Rollback: migrations/rollback/030_dissertations_eski_tizim.down.sql
BEGIN;
ALTER TABLE dissertations ADD COLUMN IF NOT EXISTS eski_tizim BOOLEAN NOT NULL DEFAULT FALSE;
COMMIT;
