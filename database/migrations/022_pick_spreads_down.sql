BEGIN;

ALTER TABLE weekly_picks DROP COLUMN IF EXISTS spread;
ALTER TABLE IF EXISTS weekly_watchlist DROP COLUMN IF EXISTS contract_spread;

COMMIT;
