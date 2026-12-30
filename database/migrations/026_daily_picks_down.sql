-- Down migration for 026_daily_picks.sql. Removes the daily picks and their history.

BEGIN;

DROP TABLE IF EXISTS daily_dropped;
DROP TABLE IF EXISTS daily_picks;

COMMIT;
