-- 027_daily_paper_trades.sql
-- Paper tracking of the daily list (BR-121, BR-143), written by
-- scheduler/scripts/paper_track.py --daily. Separate from paper_trades, which allows one open trade
-- per stock and strategy: sharing it would let the daily list block the weekly one.
-- Down: 027_daily_paper_trades_down.sql
-- Risk:  additive; the down migration drops both tables and their history.

BEGIN;

CREATE TABLE IF NOT EXISTS daily_paper_trades (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_date DATE NOT NULL,          -- the watchlist day the contract came from
    pick_date   DATE NOT NULL,          -- the day it was recommended for
    underlying_price NUMERIC(10, 4),
    fee         NUMERIC(6, 2) NOT NULL,
    symbol      TEXT NOT NULL,
    strategy    TEXT NOT NULL,
    variant     TEXT NOT NULL DEFAULT '',
    published   BOOLEAN NOT NULL,       -- false: left out of the daily picks
    expiry      DATE NOT NULL,
    legs        JSONB NOT NULL,
    opened_on   DATE NOT NULL,
    open_cash   NUMERIC(10, 4) NOT NULL,
    open_mid    NUMERIC(10, 4) NOT NULL,
    max_loss    NUMERIC(12, 2) NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    closed_on   DATE,
    close_cash  NUMERIC(10, 4),
    exit_reason TEXT,
    realized_pnl NUMERIC(12, 2),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- What the daily layer said at entry, to test its rules. NULL when filtered out.
    daily_score INTEGER,
    day_status  TEXT CHECK (day_status IN ('new', 'repeat')),
    wait_reason TEXT,
    UNIQUE (source_date, symbol, strategy, variant)
);

CREATE UNIQUE INDEX IF NOT EXISTS daily_paper_trades_one_open
    ON daily_paper_trades (symbol, strategy, variant) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS daily_paper_marks (
    trade_id   UUID NOT NULL REFERENCES daily_paper_trades (id) ON DELETE CASCADE,
    as_of      DATE NOT NULL,
    close_cash NUMERIC(10, 4),
    close_mid  NUMERIC(10, 4),
    note       TEXT,
    PRIMARY KEY (trade_id, as_of)
);

ALTER TABLE daily_paper_trades ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_paper_marks  ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS daily_paper_trades_read ON daily_paper_trades;
CREATE POLICY daily_paper_trades_read ON daily_paper_trades FOR SELECT TO authenticated USING (true);
DROP POLICY IF EXISTS daily_paper_marks_read ON daily_paper_marks;
CREATE POLICY daily_paper_marks_read ON daily_paper_marks FOR SELECT TO authenticated USING (true);

COMMIT;
