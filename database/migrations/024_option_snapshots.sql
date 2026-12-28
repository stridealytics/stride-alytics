-- 024_option_snapshots.sql
-- The last option chain saved per ticker and expiry, written by scheduler/scripts/snapshot_options.py
-- and shown by GET /api/v1/options/chain when the live request fails.
-- Down: 024_option_snapshots_down.sql
-- Risk:  additive; the down migration drops the table, which only holds copies of market data.

BEGIN;

CREATE TABLE IF NOT EXISTS option_snapshots (
    symbol     TEXT NOT NULL,
    expiry     DATE NOT NULL,
    spot       NUMERIC(12, 4) NOT NULL CHECK (spot > 0),
    contracts  JSONB NOT NULL,          -- the chain rows for this expiry
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, expiry)
);

-- Signed-in users may read; only the scheduler (service role) writes.
ALTER TABLE option_snapshots ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS option_snapshots_read ON option_snapshots;
CREATE POLICY option_snapshots_read ON option_snapshots FOR SELECT TO authenticated USING (true);

COMMIT;
