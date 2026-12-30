# StrideAlytics — Supabase Setup Guide

This guide walks through creating and configuring a Supabase project for the StrideAlytics platform.

---

## 1. Create a Supabase Project

1. Go to [https://supabase.com/dashboard/projects](https://supabase.com/dashboard/projects)
2. Click **New project**
3. Fill in:
   - **Name:** `stridealytics` (or `stridealytics-staging` / `stridealytics-prod`)
   - **Database Password:** Generate a strong password (save this!)
   - **Region:** Choose the closest to your users (e.g., `us-east-1`)
   - **Pricing Plan:** Free tier is fine to start
4. Click **Create new project** (takes 1-2 minutes)

---

## 2. Collect Project Credentials

Once the project is created, go to **Project Settings → API**:

| Setting | Where to find it | Used by |
|---------|-----------------|---------|
| `SUPABASE_URL` | Project Settings → API → Project URL | Backend, Scheduler, Frontend |
| `SUPABASE_ANON_KEY` | Project Settings → API → anon/public | Backend, Frontend |
| `SUPABASE_SERVICE_ROLE_KEY` | Project Settings → API → service_role (secret!) | Backend (server-only) |
| `SUPABASE_JWT_SECRET` | Project Settings → API → JWT Secret | Backend (auth middleware) |
| `DATABASE_URL` | Project Settings → Database → Connection string → **Transaction pooler** (port 6543). Not the Direct string: it is IPv6-only and Render's free tier is IPv4-only | Backend |

Then go to **Project Settings → General**:

| Setting | Value |
|---------|-------|
| `SUPABASE_PROJECT_REF` | The reference ID in the URL (e.g., `abcxyz` in `https://supabase.com/dashboard/project/abcxyz/settings/general`) |

---

## 3. Configure Local Environment

Copy the credentials into the local secrets template:

```bash
# From repo root
cp secrets/local.env.example secrets/local.env
```

Edit `secrets/local.env` and fill in:

```env
# Transaction pooler (copy it from the dashboard; the user is postgres.<project-ref>)
DATABASE_URL=postgresql://postgres.YOUR_PROJECT_REF:YOUR_DB_PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_ANON_KEY=eyJ... (your anon key)
SUPABASE_SERVICE_ROLE_KEY=eyJ... (your service role key)
SUPABASE_JWT_SECRET=your-jwt-secret
```

Then propagate to the sub-project `.env` files:

```bash
# Windows PowerShell
.\scripts\load-secrets.ps1 -Env local

# OR cross-platform
node scripts/load-secrets.mjs local
```

---

## 4. Run Database Migrations

### Option A: Through Supabase Dashboard (SQL Editor)

1. Go to **SQL Editor** in the Supabase Dashboard
2. Open each file from `database/migrations/` in order:
   - `001_create_health_check_table.sql`
   - `002_initial_schema.sql`
   - `003_row_level_security.sql`
   - `004_indexes_views_functions.sql`
   - `005_extended_features.sql`
   - `006_drop_subscription_plan.sql`
   - `007_persistence_logs.sql`
   - `008_market_regime.sql`
   - `009_alert_acks.sql`
   - `010_scenarios.sql`
   - `011_rule_thresholds.sql`
   - `012_trade_entry_ev.sql`
   - `013_alpha_rls_and_numeric_widen.sql` (apply `alpha/app/supabase_schema.sql` first if you use alpha)
   - `014_alpha_delete_guard.sql` (same: needs alpha's tables; it skips any that are missing)
   - `015_security_hardening.sql`
   - `018_iv_history.sql` (daily implied volatility for IV Rank)
   - `019_pick_contracts.sql` (contract, delta and share price for weekly picks; apply before deploying the backend that reads them)
   - `021_credit_spreads.sql` (bought leg of credit spreads; apply after the earlier files and before deploying the backend that reads it)
   - `026_daily_picks.sql`, `027_daily_paper_trades.sql`, `028_daily_ai_reviews.sql` (Daily Picks; apply before deploying the backend that reads them)
3. Run each one in sequence. Skip `*_down.sql` files.

If you apply them by hand, record each one afterwards so the scripts and CI know it is done (see Option C):
`INSERT INTO public.schema_migrations (filename) VALUES ('<file>.sql');` (create the table first, as in Option C).

### Option B: Via psql CLI

```bash
psql "$DATABASE_URL" -f database/migrations/001_create_health_check_table.sql
psql "$DATABASE_URL" -f database/migrations/002_initial_schema.sql
psql "$DATABASE_URL" -f database/migrations/003_row_level_security.sql
psql "$DATABASE_URL" -f database/migrations/004_indexes_views_functions.sql
psql "$DATABASE_URL" -f database/migrations/005_extended_features.sql
psql "$DATABASE_URL" -f database/migrations/006_drop_subscription_plan.sql
psql "$DATABASE_URL" -f database/migrations/007_persistence_logs.sql
psql "$DATABASE_URL" -f database/migrations/008_market_regime.sql
psql "$DATABASE_URL" -f database/migrations/009_alert_acks.sql
psql "$DATABASE_URL" -f database/migrations/010_scenarios.sql
psql "$DATABASE_URL" -f database/migrations/011_rule_thresholds.sql
psql "$DATABASE_URL" -f database/migrations/012_trade_entry_ev.sql
# 013 enables RLS on alpha tables and widens options theta/vega/rho (apply alpha/app/supabase_schema.sql first)
psql "$DATABASE_URL" -f database/migrations/013_alpha_rls_and_numeric_widen.sql
# 014 blocks TRUNCATE / mass DELETE on alpha's tables (override: SET LOCAL alpha.allow_bulk_delete = 'on')
psql "$DATABASE_URL" -f database/migrations/014_alpha_delete_guard.sql
# 015 makes portfolio_summary security_invoker, enables RLS on health_check, pins function search_path
psql "$DATABASE_URL" -f database/migrations/015_security_hardening.sql
```

Running files by hand does not record them. Prefer Option C.

### Option C: Via migration scripts (recommended)

```bash
# Windows PowerShell
.\database\scripts\apply_migrations.ps1

# Bash
./database/scripts/apply_migrations.sh
```

The scripts create `public.schema_migrations`, apply only the files not yet recorded, and record each one
in the same psql session that applies it. Re-running is safe.

If the database was already migrated by hand (SQL editor or MCP), record the files without running them, once:

```bash
BASELINE=1 ./database/scripts/apply_migrations.sh          # PowerShell: .\database\scripts\apply_migrations.ps1 -Baseline
```

The hosted project (`mhjneduprfabfxctfvdr`) was migrated through the Supabase MCP and baselined through 015.
After any migration, run the Supabase security advisors (Dashboard → Advisors): views need
`security_invoker`, `public` tables need RLS, functions need a pinned `search_path`.

---

## 5. Configure Supabase Auth

1. Go to **Authentication → Settings**
2. Under **General**:
   - Set **Site URL** to `http://localhost:5173` (for local dev)
   - Add redirect URLs: `http://localhost:5173/**`
3. Under **Email Auth**:
   - Enable email/password signups
   - Optionally disable **Confirm email** for development
4. Under **Security** → **JWT expiry**: Default 1 hour (3600 seconds) is fine

---

## 6. Enable RLS Policies

The migrations already include RLS policies (migration 003). Verify they're active:

```sql
-- Check RLS is enabled on your tables
SELECT tablename, rowsecurity 
FROM pg_tables 
WHERE schemaname = 'public';
```

---

## 7. Create Seed Data (Optional Development)

```bash
psql "$DATABASE_URL" -f database/seeds/dev_users.sql
```

This creates:
- `dev@stridealytics.com` (dev user) / password: set via Supabase dashboard
- `test@stridealytics.com` (test user)
To set passwords, go to **Authentication → Users** in the Supabase dashboard and create users manually with these emails.

---

## 8. Set Up GitHub Secrets

After deploying to Render/Vercel, add these secrets to your GitHub repository:

**Settings → Secrets and variables → Actions → New repository secret:**

```bash
SUPABASE_URL                   # From step 2
SUPABASE_ANON_KEY              # From step 2
SUPABASE_SERVICE_ROLE_KEY      # From step 2
SUPABASE_JWT_SECRET            # From step 2
SUPABASE_ACCESS_TOKEN          # Supabase → Account → Access Tokens → Generate token
SUPABASE_PROJECT_REF_STAGING   # Project reference ID
SUPABASE_PROJECT_REF_PROD      # Production project reference ID
SLACK_WEBHOOK                  # For failure alerts (optional)
SENDGRID_API_KEY               # Only if you add email later (optional; Slack/Discord is the default)
```

For Vercel deploy:
```bash
VERCEL_TOKEN                   # vercel.com → Account → Tokens
VERCEL_ORG_ID                  # vercel.com → Team → Settings
VERCEL_PROJECT_ID              # vercel.com → Project → Settings
```

For Render deploy:
```bash
RENDER_STAGING_DEPLOY_HOOK     # Render → staging service → Deploy Hook
RENDER_PROD_DEPLOY_HOOK        # Render → production service → Deploy Hook
```

---

## 9. Verify Setup

Start the backend and verify it connects:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

Uvicorn's reload mode selects Psycopg's required `SelectorEventLoop` on
Windows. The repository's `run.py` entry point also selects it explicitly.

Check the health endpoint:
```bash
curl http://localhost:8000/api/v1/health
# Expected: {"success":true,"data":{"status":"ok"}}
```

---

## Quick Reference

```bash
# All credentials in one place after setup:
#   secrets/local.env     → local dev credentials
#   secrets/staging.env   → staging credentials  
#   secrets/production.env → production credentials

# Propagate secrets to .env files:
.\scripts\load-secrets.ps1 -Env local      # Windows
node scripts/load-secrets.mjs local        # Cross-platform

# Run backend:
cd backend && uv run uvicorn app.main:app --reload

# Run frontend:
cd frontend && npm run dev

# Run scheduler script manually:
cd scheduler && python scripts/generate_picks.py

# Run tests:
cd backend && uv run pytest -v

## Free-tier hardening checklist

- **Disable public signup**: Authentication → Providers → Email → turn off "Allow new users to sign up", then create your own user under Authentication → Users. The API also refuses `/auth/signup` unless `ALLOW_SIGNUP=true`.
- **Use the service_role key** only in GitHub secrets, alpha and the scheduler; never in the frontend. The alpha tables have RLS on and no policies, so the public anon key cannot read or write them.
- **JWT signing**: the API verifies both the legacy shared secret (`SUPABASE_JWT_SECRET`, HS256) and asymmetric signing keys (JWKS derived from `SUPABASE_URL`).
- **Retention**: `.github/workflows/weekly.yml` runs `scheduler/scripts/prune_data.py` (expired options, alpha rows older than 180 days, old picks and screener history). Run it once with the `prune_dry_run` input to see what it would delete.
