-- 018_iv_history.sql
-- At-the-money implied volatility per ticker per trading day, written by scheduler/scripts/record_iv.py
-- and read by the ticker analysis to work out IV Rank.
-- Down: 018_iv_history_down.sql
-- Risk:  additive; the down migration drops the table and its history.

BEGIN;

CREATE TABLE IF NOT EXISTS iv_history (
    ticker     TEXT NOT NULL,
    as_of      DATE NOT NULL,
    atm_iv     NUMERIC(6, 4) NOT NULL CHECK (atm_iv > 0),
    dte        SMALLINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, as_of)
);

-- Signed-in users may read; only the backend (database role) and the scheduler (service role) write.
ALTER TABLE iv_history ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS iv_history_read ON iv_history;
CREATE POLICY iv_history_read ON iv_history
    FOR SELECT TO authenticated USING (true);

COMMIT;
