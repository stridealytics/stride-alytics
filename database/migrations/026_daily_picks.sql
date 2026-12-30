-- 026_daily_picks.sql
-- Daily picks, written by scheduler/scripts/generate_daily_picks.py and read by
-- GET /api/v1/daily-picks. Separate from weekly_picks: neither job touches the other's rows.
-- Down: 026_daily_picks_down.sql
-- Risk:  additive; the down migration drops both tables and their history.

BEGIN;

CREATE TABLE IF NOT EXISTS daily_picks (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pick_date        DATE NOT NULL,          -- the trading day the pick is for
    symbol           TEXT NOT NULL,
    company_name     TEXT,
    sector           TEXT,
    side             TEXT NOT NULL CHECK (side IN ('call', 'put', 'stock')),
    strike           NUMERIC(10, 2),
    long_strike      NUMERIC(10, 2),
    expiry           DATE,
    entry_price      NUMERIC(10, 4) NOT NULL,
    target_price     NUMERIC(10, 4),
    stop_loss        NUMERIC(10, 4),
    underlying_price NUMERIC(10, 4),
    delta            NUMERIC(5, 4),
    contract_note    TEXT,
    spread           JSONB,
    rationale        TEXT NOT NULL,
    confidence       NUMERIC(3, 2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    generated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- The daily layer (BR-140 to BR-143)
    price_change_pct NUMERIC(8, 2),          -- since compared_to
    iv_change        NUMERIC(8, 4),
    compared_to      DATE,                   -- the previous published day, NULL for the first
    day_status       TEXT NOT NULL CHECK (day_status IN ('new', 'repeat')),
    days_listed      INTEGER NOT NULL DEFAULT 1,
    daily_score      INTEGER NOT NULL,
    daily_rank       INTEGER NOT NULL,
    wait_reason      TEXT,
    UNIQUE (pick_date, symbol)
);

-- Stocks on the previous list that are not on this one.
CREATE TABLE IF NOT EXISTS daily_dropped (
    pick_date DATE NOT NULL,
    symbol    TEXT NOT NULL,
    reason    TEXT NOT NULL CHECK (reason IN ('screen', 'ranked_out')),
    PRIMARY KEY (pick_date, symbol)
);

-- Signed-in users may read; only the backend (database role) and the scheduler (service role) write.
ALTER TABLE daily_picks   ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_dropped ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS daily_picks_read ON daily_picks;
CREATE POLICY daily_picks_read ON daily_picks FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS daily_dropped_read ON daily_dropped;
CREATE POLICY daily_dropped_read ON daily_dropped FOR SELECT TO authenticated USING (true);

COMMIT;
