-- 025_ai_reviews.sql
-- AI opinions on the top weekly picks, written by scheduler/scripts/review_picks.py and the
-- backend, and read by GET /api/v1/ai/top-picks. Advisory: nothing else reads this table.
-- Down: 025_ai_reviews_down.sql
-- Risk:  additive; the down migration drops the table and the saved opinions.

BEGIN;

CREATE TABLE IF NOT EXISTS ai_reviews (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id         UUID NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('pick', 'compare')),
    source         TEXT NOT NULL CHECK (source IN ('auto', 'manual')),
    week_of        DATE NOT NULL,
    symbol         TEXT NOT NULL DEFAULT '',
    pick_id        UUID,                -- no foreign key: weekly_picks is pruned
    model          TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    input          JSONB NOT NULL,      -- what the model was given: market data only
    output         JSONB,
    verdict        TEXT CHECK (verdict IN ('support', 'caution', 'avoid')),
    error          TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ai_reviews_week ON ai_reviews (week_of, created_at DESC);

-- Signed-in users may read; only the backend (database role) and the scheduler (service role) write.
ALTER TABLE ai_reviews ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS ai_reviews_read ON ai_reviews;
CREATE POLICY ai_reviews_read ON ai_reviews FOR SELECT TO authenticated USING (true);

COMMIT;
