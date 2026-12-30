-- Down migration for 027_daily_paper_trades.sql. Removes the daily paper trades and their history.

BEGIN;

DROP TABLE IF EXISTS daily_paper_marks;
DROP TABLE IF EXISTS daily_paper_trades;

COMMIT;
