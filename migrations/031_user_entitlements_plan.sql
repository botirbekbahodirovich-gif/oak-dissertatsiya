-- user_entitlements.plan: which Premium tariff a row came from (week / month / year).
-- The AI topic-analysis allowance depends on it (blueprints/payments.PREMIUM_PLANS:
-- weekly 10 per 7 days, monthly and yearly 30 per calendar month).
-- NULL on older rows and on credit rows; the code reads NULL as 'month'.
-- No data is rewritten. blueprints/payments._ensure_schema runs the same
-- statement lazily, so applying this file twice (or after the app) is a no-op.
-- Rollback: migrations/rollback/031_user_entitlements_plan.down.sql
BEGIN;

ALTER TABLE user_entitlements ADD COLUMN IF NOT EXISTS plan VARCHAR(10);

COMMIT;
