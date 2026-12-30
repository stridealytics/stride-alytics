-- Down migration for 028_daily_ai_reviews.sql. Removes the daily AI opinions.

BEGIN;

DROP TABLE IF EXISTS daily_ai_reviews;

COMMIT;
