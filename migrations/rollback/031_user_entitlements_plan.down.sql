-- Rollback of 031_user_entitlements_plan.sql. Run by hand, together with the
-- code rollback (the new code re-adds the column on its first payments query).
-- The tariff of each Premium row is lost; expiry dates are not touched.
BEGIN;
ALTER TABLE user_entitlements DROP COLUMN IF EXISTS plan;
COMMIT;
