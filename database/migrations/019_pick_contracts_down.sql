-- Rollback for migration 019 (drops the stored contracts)
BEGIN;
ALTER TABLE weekly_picks
    DROP COLUMN IF EXISTS underlying_price,
    DROP COLUMN IF EXISTS delta,
    DROP COLUMN IF EXISTS contract_note;
ALTER TABLE IF EXISTS weekly_watchlist
    DROP COLUMN IF EXISTS contract_expiry,
    DROP COLUMN IF EXISTS contract_strike,
    DROP COLUMN IF EXISTS contract_credit,
    DROP COLUMN IF EXISTS contract_delta,
    DROP COLUMN IF EXISTS contract_note;
COMMIT;
