-- 020_pick_sector.sql
-- Adds sector label to weekly_picks so the pick card can show the GICS sector
-- without a join. Populated by scheduler/scripts/generate_picks.py from the
-- weekly_watchlist row (which already stores sector via WATCHLIST_COLUMNS).
-- Down: 020_pick_sector_down.sql
-- Risk: additive nullable column.

BEGIN;

ALTER TABLE weekly_picks ADD COLUMN IF NOT EXISTS sector TEXT;

COMMIT;
