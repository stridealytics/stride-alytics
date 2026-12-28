-- 023_paper_trades.sql
-- Paper tracking of the screener's contracts (BR-121), written by
-- scheduler/scripts/paper_track.py and read by GET /api/v1/paper/report.
-- Kept apart from trades. Each row copies its contract, because weekly_picks is pruned.
-- Down: 023_paper_trades_down.sql
-- Risk:  additive; the down migration drops both tables and their history.

BEGIN;

CREATE TABLE IF NOT EXISTS paper_trades (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_date DATE NOT NULL,          -- the watchlist day the contract came from
    week_of     DATE NOT NULL,          -- Monday of the week it was recommended for
    underlying_price NUMERIC(10, 4),    -- share price on the watchlist day
    fee         NUMERIC(6, 2) NOT NULL,    -- dollars per contract per leg, at entry
    symbol      TEXT NOT NULL,
    strategy    TEXT NOT NULL,
    variant     TEXT NOT NULL DEFAULT '',  -- debit spreads: 'A' or 'B'
    published   BOOLEAN NOT NULL,       -- false: left out of the weekly picks
    expiry      DATE NOT NULL,
    legs        JSONB NOT NULL,
    opened_on   DATE NOT NULL,
    open_cash   NUMERIC(10, 4) NOT NULL,   -- per share: + received, - paid
    open_mid    NUMERIC(10, 4) NOT NULL,
    max_loss    NUMERIC(12, 2) NOT NULL,   -- dollars, one contract
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    closed_on   DATE,
    close_cash  NUMERIC(10, 4),
    exit_reason TEXT,
    realized_pnl NUMERIC(12, 2),           -- dollars after fees
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_date, symbol, strategy, variant)
);

-- A pick repeated while its trade is still open is not counted twice.
CREATE UNIQUE INDEX IF NOT EXISTS paper_trades_one_open
    ON paper_trades (symbol, strategy, variant) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS paper_marks (
    trade_id   UUID NOT NULL REFERENCES paper_trades (id) ON DELETE CASCADE,
    as_of      DATE NOT NULL,
    close_cash NUMERIC(10, 4),   -- NULL when a quote was missing
    close_mid  NUMERIC(10, 4),
    note       TEXT,
    PRIMARY KEY (trade_id, as_of)
);

-- Daily share closes of recommended symbols, for the history page.
CREATE TABLE IF NOT EXISTS stock_closes (
    symbol      TEXT NOT NULL,
    as_of       DATE NOT NULL,
    close       NUMERIC(12, 4) NOT NULL CHECK (close > 0),
    split_ratio NUMERIC(10, 4),     -- set on the day of a stock split
    PRIMARY KEY (symbol, as_of)
);

-- Signed-in users may read; only the backend (database role) and the scheduler (service role) write.
ALTER TABLE paper_trades ENABLE ROW LEVEL SECURITY;
ALTER TABLE paper_marks  ENABLE ROW LEVEL SECURITY;
ALTER TABLE stock_closes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS stock_closes_read ON stock_closes;
CREATE POLICY stock_closes_read ON stock_closes FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS paper_trades_read ON paper_trades;
CREATE POLICY paper_trades_read ON paper_trades FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS paper_marks_read ON paper_marks;
CREATE POLICY paper_marks_read ON paper_marks FOR SELECT TO authenticated USING (true);

COMMIT;
