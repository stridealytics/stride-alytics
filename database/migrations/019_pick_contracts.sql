-- 019_pick_contracts.sql
-- The single short contract chosen for a weekly pick (alpha/app/screener/pick_contract.py):
-- alpha stores it on weekly_watchlist, scheduler/scripts/generate_picks.py copies it to weekly_picks.
-- Down: 019_pick_contracts_down.sql
-- Risk:  additive nullable columns.

BEGIN;

ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS underlying_price NUMERIC(10, 4);
ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS delta            NUMERIC(5, 4);
ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS contract_note    TEXT;

ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_expiry TEXT;
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_strike NUMERIC;
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_credit NUMERIC;
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_delta  NUMERIC;
ALTER TABLE IF EXISTS weekly_watchlist ADD COLUMN IF NOT EXISTS contract_note   TEXT;

COMMIT;
