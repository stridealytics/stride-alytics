-- 021_credit_spreads.sql
-- Stores the bought leg of a credit spread (BR-110–117): on a trade, and on a weekly pick
-- (alpha writes weekly_watchlist, scheduler/scripts/generate_picks.py copies it to weekly_picks).
-- Apply BEFORE deploying the backend that reads these columns.
-- Down: 021_credit_spreads_down.sql
-- Risk:  additive nullable columns.

BEGIN;

ALTER TABLE trades       ADD COLUMN IF NOT EXISTS long_strike NUMERIC(10, 2);
ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS long_strike NUMERIC(10, 2);
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_long_strike NUMERIC;

COMMIT;
