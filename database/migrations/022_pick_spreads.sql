-- 022_pick_spreads.sql
-- Iron condors and debit spreads on weekly picks: legs, expiry and exit levels as one JSON value
-- (alpha writes weekly_watchlist, scheduler/scripts/generate_picks.py copies it to weekly_picks).
-- Apply BEFORE deploying the backend that reads weekly_picks.spread.
-- Down: 022_pick_spreads_down.sql
-- Risk:  additive nullable columns.

BEGIN;

ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS spread JSONB;
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_spread JSONB;

COMMIT;
