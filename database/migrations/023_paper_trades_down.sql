-- Reverses 023_paper_trades.sql. Deletes the paper tracking history.
BEGIN;
DROP TABLE IF EXISTS stock_closes;
DROP TABLE IF EXISTS paper_marks;
DROP TABLE IF EXISTS paper_trades;
COMMIT;
