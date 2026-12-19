-- Rollback for migration 021 (drops the stored bought legs)
BEGIN;
ALTER TABLE trades DROP COLUMN IF EXISTS long_strike;
ALTER TABLE weekly_picks DROP COLUMN IF EXISTS long_strike;
ALTER TABLE IF EXISTS weekly_watchlist DROP COLUMN IF EXISTS contract_long_strike;
COMMIT;
