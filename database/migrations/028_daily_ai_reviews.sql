-- 028_daily_ai_reviews.sql
-- AI opinions on the top daily picks, written by scheduler/scripts/review_picks.py --daily and the
-- backend. Advisory: nothing else reads this table. Kept apart from ai_reviews, whose week_of is a
-- Monday that a daily date would collide with.
-- Down: 028_daily_ai_reviews_down.sql
-- Risk:  additive; the down migration drops the table and the saved opinions.

BEGIN;

CREATE TABLE IF NOT EXISTS daily_ai_reviews (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id         UUID NOT NULL,
    kind           TEXT NOT NULL CHECK (kind IN ('pick', 'compare')),
    source         TEXT NOT NULL CHECK (source IN ('auto', 'manual')),
    pick_date      DATE NOT NULL,
    symbol         TEXT NOT NULL DEFAULT '',
    pick_id        UUID,                -- no foreign key: daily_picks is pruned
    model          TEXT NOT NULL,
    prompt_version INTEGER NOT NULL,
    input          JSONB NOT NULL,      -- what the model was given: market data only
    output         JSONB,
    verdict        TEXT CHECK (verdict IN ('support', 'caution', 'avoid')),
    error          TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS daily_ai_reviews_day ON daily_ai_reviews (pick_date, created_at DESC);

ALTER TABLE daily_ai_reviews ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS daily_ai_reviews_read ON daily_ai_reviews;
CREATE POLICY daily_ai_reviews_read ON daily_ai_reviews FOR SELECT TO authenticated USING (true);

COMMIT;
