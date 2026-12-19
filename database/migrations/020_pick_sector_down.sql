-- 020_pick_sector_down.sql
-- Reverses 020_pick_sector.sql

BEGIN;

ALTER TABLE weekly_picks DROP COLUMN IF EXISTS sector;

COMMIT;
