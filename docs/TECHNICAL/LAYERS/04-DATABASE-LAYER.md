# StrideAlytics — Database Layer

**Supabase PostgreSQL + Auth database architecture**

---

## Overview

The **Database Layer** provides persistent data storage, user authentication, and authorization using Supabase (PostgreSQL-based platform as a service).

**Key Characteristics:**
- ✅ PostgreSQL 15+ relational database
- ✅ Supabase Auth for JWT-based authentication
- ✅ Row-Level Security (RLS) for authorization
- ✅ Real-time capabilities (optional)
- ✅ Automated backups
- ✅ Edge functions (optional)
- ✅ Full-text search
- ✅ Version-controlled migrations

---

## Current state (2026-12-29)

Where this differs from the text below, this section is right.

- **Application tables:** `ai_reviews`, `daily_ai_reviews`, `daily_picks`, `daily_dropped`, `daily_paper_trades`, `daily_paper_marks`, `alert_acks`, `weekly_picks`, `iv_history`, `signal_log`, `audit_events`, `market_regime`, `options`, `paper_trades`, `paper_marks`, `stock_closes`, `portfolios`, `scenarios`, `option_snapshots`, `ticker_universe`, `trades`, `users`, `user_settings`, `watchlists`, `watchlist_items`, `symbol_flags`.
- **Alpha tables** (`alpha/app/supabase_schema.sql`): `daily_metrics`, `option_scores`, `bands`, `weekly_watchlist`, `alpha_trades`, `alpha_audit_log`, `ticker_universe`, `alpha_state`.
- The latest migration is `028_daily_ai_reviews`. There is no `trade_log` table. Relations: [data model](../02-SYSTEM-DIAGRAMS.md).

## 1. Technology Stack

| Tool | Purpose |
|------|---------|
| **PostgreSQL** | Database engine (v15+) |
| **Supabase** | Managed PostgreSQL platform |
| **Supabase Auth** | Authentication layer |
| **RLS Policies** | Row-level security |
| **Migrations** | Schema versioning |
| **pg_cron** | Scheduled jobs (optional) |
| **pgvector** | Vector search (optional) |

---

## 2. Core Schema

### Users Table

```sql
CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT auth.uid(),
  email TEXT UNIQUE NOT NULL,
  username TEXT,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP DEFAULT now(),
  
  FOREIGN KEY (id) REFERENCES auth.users(id) ON DELETE CASCADE
);

ALTER TABLE users ENABLE ROW LEVEL SECURITY;

-- RLS Policy: Users can only view their own data
CREATE POLICY "Users can view own data"
  ON users FOR SELECT
  USING (auth.uid() = id);
```

### Portfolios Table

```sql
CREATE TABLE portfolios (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  description TEXT,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP DEFAULT now()
);

ALTER TABLE portfolios ENABLE ROW LEVEL SECURITY;

-- RLS Policy: Users can only access their portfolios
CREATE POLICY "Users can view own portfolios"
  ON portfolios FOR SELECT
  USING (auth.uid() = user_id);

CREATE POLICY "Users can insert own portfolios"
  ON portfolios FOR INSERT
  WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can update own portfolios"
  ON portfolios FOR UPDATE
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can delete own portfolios"
  ON portfolios FOR DELETE
  USING (auth.uid() = user_id);
```

### Options Table

```sql
CREATE TABLE options (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  symbol TEXT NOT NULL,
  strike DECIMAL(10, 2) NOT NULL,
  expiry DATE NOT NULL,
  option_type VARCHAR(4) CHECK (option_type IN ('call', 'put')),
  bid DECIMAL(10, 4),
  ask DECIMAL(10, 4),
  last_price DECIMAL(10, 4),
  implied_vol DECIMAL(5, 4),
  delta DECIMAL(5, 4),
  gamma DECIMAL(7, 6),
  theta DECIMAL(10, 4),
  vega DECIMAL(10, 4),
  rho DECIMAL(10, 4),
  open_interest INT,
  volume INT,
  updated_at TIMESTAMP DEFAULT now(),
  
  UNIQUE(symbol, strike, expiry, option_type)
);

-- Index for faster queries
CREATE INDEX idx_options_symbol_expiry ON options(symbol, expiry);
CREATE INDEX idx_options_greeks ON options(delta, gamma, theta);
```

### Trades Table

```sql
CREATE TABLE trades (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  portfolio_id UUID REFERENCES portfolios(id) ON DELETE SET NULL,
  symbol TEXT NOT NULL,
  trade_type VARCHAR(4) CHECK (trade_type IN ('call', 'put', 'stock')),
  direction VARCHAR(4) CHECK (direction IN ('long', 'short')),
  entry_price DECIMAL(10, 4) NOT NULL,
  exit_price DECIMAL(10, 4),
  entry_date DATE NOT NULL,
  exit_date DATE,
  quantity INT NOT NULL,
  pnl DECIMAL(12, 2) GENERATED ALWAYS AS (
    CASE 
      WHEN direction = 'long' THEN quantity * (exit_price - entry_price)
      WHEN direction = 'short' THEN quantity * (entry_price - exit_price)
    END
  ) STORED,
  notes TEXT,
  created_at TIMESTAMP DEFAULT now(),
  updated_at TIMESTAMP DEFAULT now()
);

ALTER TABLE trades ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can manage own trades"
  ON trades FOR ALL
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
```

### Regime Table

```sql
CREATE TABLE market_regime (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  date DATE NOT NULL UNIQUE,
  regime VARCHAR(20) NOT NULL,
  confidence DECIMAL(3, 2),
  volatility DECIMAL(5, 4),
  trend VARCHAR(10),
  updated_at TIMESTAMP DEFAULT now()
);

CREATE INDEX idx_regime_date ON market_regime(date DESC);
```

---

## 3. Views

### Portfolio Summary View

```sql
CREATE VIEW portfolio_summary AS
SELECT 
  p.id,
  p.user_id,
  p.name,
  COUNT(t.id) as total_trades,
  SUM(CASE WHEN t.exit_date IS NULL THEN 1 ELSE 0 END) as open_trades,
  SUM(t.pnl) as total_pnl,
  AVG(t.pnl) as avg_pnl
FROM portfolios p
LEFT JOIN trades t ON p.id = t.portfolio_id
GROUP BY p.id;
```

---

## 4. Migrations

### Migration Structure

```sql
-- database/migrations/001_initial_schema.sql
-- Creates initial tables

-- database/migrations/002_add_auth_policies.sql
-- Adds RLS policies

-- database/migrations/003_add_indexes.sql
-- Creates performance indexes

-- database/migrations/004_add_functions.sql
-- Creates stored functions
```

### Running Migrations

```bash
# Using Supabase CLI
supabase migration new create_users_table
supabase migration up

# Or manually in Supabase console
```

---

## 5. Functions & Triggers

### Calculate Portfolio Stats Function

```sql
CREATE OR REPLACE FUNCTION calculate_portfolio_stats(portfolio_id UUID)
RETURNS TABLE (total_pnl DECIMAL, win_rate DECIMAL, total_trades INT) AS $$
BEGIN
  RETURN QUERY
  SELECT 
    SUM(pnl)::DECIMAL,
    (SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END)::DECIMAL / COUNT(*)) * 100,
    COUNT(*)::INT
  FROM trades
  WHERE trades.portfolio_id = $1;
END;
$$ LANGUAGE plpgsql;
```

### Update Updated_At Trigger

```sql
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_portfolios_updated_at
BEFORE UPDATE ON portfolios
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_trades_updated_at
BEFORE UPDATE ON trades
FOR EACH ROW
EXECUTE FUNCTION update_updated_at();
```

---

## 6. Authentication Setup

### User Registration Flow

```typescript
// Frontend/Backend
const { user, session } = await supabase.auth.signUpWithPassword({
  email: 'user@example.com',
  password: 'secure-password',
});

// Supabase automatically creates auth.users record
// Trigger creates corresponding users table record
```

### JWT Token Flow

```
1. User signs up/logs in
2. Supabase Auth generates JWT token
3. Token contains user ID in 'sub' claim
4. RLS policies use auth.uid() to verify access
5. Only user's own data is returned
```

---

## 7. Row-Level Security (RLS)

### How RLS Works

```sql
-- Table with RLS enabled
ALTER TABLE portfolios ENABLE ROW LEVEL SECURITY;

-- Policy: Only portfolio owner can SELECT
CREATE POLICY "portfolio_select_policy"
  ON portfolios
  FOR SELECT
  USING (auth.uid() = user_id);

-- Policy: Only portfolio owner can INSERT
CREATE POLICY "portfolio_insert_policy"
  ON portfolios
  FOR INSERT
  WITH CHECK (auth.uid() = user_id);

-- Policy: Only portfolio owner can UPDATE
CREATE POLICY "portfolio_update_policy"
  ON portfolios
  FOR UPDATE
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

-- Policy: Only portfolio owner can DELETE
CREATE POLICY "portfolio_delete_policy"
  ON portfolios
  FOR DELETE
  USING (auth.uid() = user_id);
```

### Testing RLS

```typescript
// As authenticated user
const { data } = await supabase
  .from('portfolios')
  .select()
  .eq('user_id', 'other-user-id');
// Returns empty due to RLS policy
```

---

## 8. Queries & Optimization

### Efficient Query Examples

```typescript
// Good: Use SELECT with necessary columns only
const { data } = await supabase
  .from('trades')
  .select('id, symbol, entry_price, exit_price')
  .eq('user_id', userId);

// Good: Use filters and pagination
const { data } = await supabase
  .from('trades')
  .select()
  .eq('user_id', userId)
  .range(0, 50); // Pagination

// Good: Use appropriate indexes
const { data } = await supabase
  .from('options')
  .select()
  .match({ symbol: 'AAPL', expiry: '2026-12-31' });
```

---

## 9. Real-Time Subscriptions (Optional)

### Real-Time Setup

```typescript
// Listen to trades changes
const subscription = supabase
  .channel('trades-updates')
  .on(
    'postgres_changes',
    {
      event: '*',
      schema: 'public',
      table: 'trades',
      filter: `user_id=eq.${userId}`,
    },
    (payload) => {
      console.log('Trade updated:', payload);
      // Update UI in real-time
    }
  )
  .subscribe();
```

---

## 10. Backups & Recovery

### Automatic Backups
- Supabase performs automatic daily backups
- 30-day retention policy
- Point-in-time recovery available

### Manual Backup

```bash
# Export database
pg_dump -h db.instance.supabase.co \
  -U postgres \
  -d postgres > backup.sql

# Import backup
psql -h db.instance.supabase.co \
  -U postgres \
  -d postgres < backup.sql
```

---

## 11. Performance Optimization

### Indexes

```sql
-- Fast symbol lookups
CREATE INDEX idx_options_symbol ON options(symbol);

-- Fast date range queries
CREATE INDEX idx_trades_date ON trades(entry_date, exit_date);

-- Fast foreign key joins
CREATE INDEX idx_trades_user ON trades(user_id);
CREATE INDEX idx_portfolios_user ON portfolios(user_id);

-- Compound index for common queries
CREATE INDEX idx_options_query ON options(symbol, expiry, option_type);
```

### Query Analysis

```sql
-- Analyze query performance
EXPLAIN ANALYZE
SELECT * FROM options
WHERE symbol = 'AAPL'
AND expiry = '2026-12-31';
```

---

## 12. Data Types Reference

| Type | PostgreSQL | Use Case |
|------|-----------|----------|
| UUID | UUID | Unique identifiers |
| TEXT | TEXT | Unlimited strings |
| VARCHAR(n) | VARCHAR(n) | Fixed-length strings |
| DECIMAL(p,s) | DECIMAL(10,4) | Financial values |
| DATE | DATE | Dates |
| TIMESTAMP | TIMESTAMP | Timestamps with tz |
| INT | INT | Whole numbers |
| BOOLEAN | BOOLEAN | True/false |
| JSONB | JSONB | Complex objects |

---

## 13. Connection String

```
postgresql://postgres:[password]@db.[instance].supabase.co:5432/postgres
```

---

## 14. Best Practices

✅ **DO:**
- Enable RLS on all tables with user data
- Use appropriate indexes
- Migrate schema changes with migrations
- Backup regularly
- Monitor query performance
- Use prepared statements
- Validate data at application level

❌ **DON'T:**
- Disable RLS for convenience
- Over-index tables
- Store secrets in database
- Perform heavy calculations in SQL
- Skip migrations
- Hardcode connection strings

---

## Next Steps

- **View Diagrams?** → [02-SYSTEM-DIAGRAMS](../02-SYSTEM-DIAGRAMS.md)
- **Scheduler Layer?** → [05-SCHEDULER-LAYER](./05-SCHEDULER-LAYER.md)
- **Deployment?** → [06-DEPLOYMENT-LAYER](./06-DEPLOYMENT-LAYER.md)

---

**Version:** A | **Last Updated:** 2026-06-15

---

## 15. Persistence and logs (migration 007)

Migration `007_persistence_logs.sql` (down file included) added what the backend needs to store user data durably.

| Table / change | Purpose |
|---|---|
| `trades` + `strike`, `expiry`, `strategy`, `layer`, `band`, `risk_amount`, `credit` | Contract detail needed for DTE, Greeks, risk and band caps |
| `user_settings` + `account_size`, `base_risk_pct`, `growth_risk_pct`, `min_equity`, `band_caps`, `regime_weights`, `widget_toggles`, `enforce_gate`, `disclaimer_accepted_at` | Risk budget, guardrails and rule configuration |
| `watchlists`, `watchlist_items` | User symbol lists (RLS: owner only) |
| `symbol_flags` | Manual per-symbol NewsFlag used by DNT rule BR-021 |
| `signal_log` | Rule/gate decisions, including blocked signals (BR-061) |
| `audit_events` | Who changed what, with before/after (BR-060/062) |

**Append-only logs.** `signal_log` and `audit_events` are protected in two layers: RLS gives the owner only SELECT and INSERT (no UPDATE/DELETE policies), and a trigger (`prevent_log_mutation`) raises on UPDATE, DELETE and TRUNCATE for every role. They deliberately have no foreign key to `users`, so deleting a user neither deletes nor is blocked by history. The application adds a third guard (`ImmutableRecordError`).

**Name collisions.** The alpha pipeline's `supabase_schema.sql` also defines tables named `trades` and `audit_log` with different columns. If both are created in one Supabase project they clash. The new audit table is therefore called `audit_events`; the `trades` clash predates this migration (see `docs/TODO/PENDING-WORK.md`).

**Dev/test database.** The backend uses PostgreSQL when `DATABASE_URL` is set and an in-memory SQLite database otherwise (data is lost on restart; a warning is logged). The ORM models define the schema for SQLite; the `.sql` migrations are the source of truth for PostgreSQL, so keep the two in step.

## 16. Market regime history (migration 008)

`008_market_regime.sql` (down file included) adds `market_regime`: one row per day (`as_of` primary key) with the 0–100 `score`, `state` (DEFENSIVE / NORMAL / GROWTH / UNKNOWN), the sub-score `components`, the `weights` used, `vix`, `iv_rank`, `market_down` and `source`.

It is shared by all users and always stored with the **default weights**, so the history is comparable day to day; your own weights only change the score shown to you live. Everyone can read it (RLS read policy); there are no client write policies, so only the backend (database role) and the scheduler (service role) write it. An unavailable score is never stored.

## 17. Alert acknowledgements (migration 009)

`009_alert_acks.sql` (down file included) adds `alert_acks`: one row per acknowledged alert, keyed by `user_id`, `trade_id` and the alert `code`, with `severity`, `note`, `acknowledged_at` and `resolved_at`. A partial unique index allows only one **active** (unresolved) acknowledgement per trade and code. When the alert stops firing or the trade closes, the row is marked resolved, so the same alert can be acknowledged again if it returns. Row-level security limits each row to its owner.

The Weekly Picks page reads the existing `weekly_picks` table (written by the scheduler); the backend only reads it. Migration 016 adds a nullable `company_name` column, filled by `generate_picks.py` (best-effort yfinance lookup, also backfilled onto the current week's rows on re-run). Migration 019 adds nullable `underlying_price`, `delta` and `contract_note` to `weekly_picks`, and `contract_expiry`, `contract_strike`, `contract_credit`, `contract_delta` and `contract_note` to `weekly_watchlist`.

## 18. Saved scenarios (migration 010)

`010_scenarios.sql` (down file included) adds `scenarios`: a user's named stress tests with their shocks (`params`: `spot_pct`, `iv_shift`, `days_forward`) in JSONB, unique per user and name. Row-level security limits each row to its owner. Saving and deleting a scenario writes an `audit_events` row.

## 19. Rule thresholds (migration 011)

`011_rule_thresholds.sql` (down file included) adds `user_settings.thresholds` (JSONB, default `{}`). It holds only the rule thresholds the user changed; any missing key uses the default in `backend/app/domain/thresholds.py`, which also defines each key's allowed range. Changes go through `PUT /settings` and write a `settings.update` row to `audit_events` (before and after values).

## 20. Entry EV on trades (migration 012)

`012_trade_entry_ev.sql` (down file included) adds `trades.entry_ev` (NUMERIC(12,2), nullable): the expected value in dollars computed when a short option was opened (`app/domain/ev.py:entry_ev`: PoP from the live delta, gain = the credit kept, loss = the risk amount). It is NULL for stock, long options, back-dated entries and anything missing an input. `/analytics/ev-calibration` averages it per layer.


## 21. Alpha RLS and wider Greeks (migration 013)

`013_alpha_rls_and_numeric_widen.sql` enables row-level security, with no policies, on alpha's tables (`daily_metrics`, `option_scores`, `bands`, `weekly_watchlist`, `ticker_universe`, `alpha_trades`, `alpha_audit_log`, `alpha_state`). They live in `public`, so without RLS the public anon key could read them; alpha, the scheduler and Streamlit use the service-role key, which bypasses RLS. It skips any table that does not exist. It also widens `options.theta`, `vega` and `rho` from `NUMERIC(5,4)` to `NUMERIC(10,4)`, because a high strike or long expiry can exceed 9.9999 and fail the upsert.

## 22. Alpha delete guard (migration 014)

`014_alpha_delete_guard.sql` adds triggers so a mistake cannot wipe alpha's data: `ticker_universe` and `alpha_state` refuse DELETE and TRUNCATE; the four daily tables (`daily_metrics`, `option_scores`, `bands`, `weekly_watchlist`) refuse TRUNCATE and any single DELETE that removes 25 or more rows and more than half the table. To do it on purpose, in the SQL editor: `BEGIN; SET LOCAL alpha.allow_bulk_delete = 'on'; DELETE ...; COMMIT;`. It guards against mistakes, not against someone who can drop the trigger. Skips tables that do not exist.

## 23. Security hardening (migration 015)

`015_security_hardening.sql` fixes what the Supabase advisors flagged after 001–014: `portfolio_summary` is `security_invoker` (it used to run as its owner and bypass RLS, exposing every user's totals to the anon key); `health_check` has RLS enabled (no policy, so anon is denied); and the six trigger/helper functions have `search_path = public, pg_temp`. It assumes the backend's `DATABASE_URL` role owns the tables or has BYPASSRLS (Supabase's `postgres` role does) and needs PostgreSQL 15+.

## 24. Migration tracking

Applied files are recorded in `public.schema_migrations` (`filename`, `applied_at`; RLS on, no policy). `database/scripts/apply_migrations.*` and `.github/workflows/database-migrate.yml` apply only unrecorded files. The hosted project was migrated through the Supabase MCP, so Supabase's own `supabase_migrations` history holds grouped entries; `schema_migrations` is the record that matches the repo files.

## 25. Daily picks (migrations 026–028)

`026` adds `daily_picks` (unique `pick_date`, `symbol`) and `daily_dropped`; `027` `daily_paper_trades` and `daily_paper_marks`; `028` `daily_ai_reviews`. They mirror the weekly tables so that neither list can overwrite or block the other, and authenticated users may only read them. `prune_data.py` removes daily picks, dropped names and daily AI reviews after the picks retention period; paper trades are kept, as for weekly.
