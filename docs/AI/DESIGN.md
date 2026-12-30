# AI: Architecture and Design

[AI documentation index](README.md)

## Architecture

The AI layer reads from the rule-based system and writes only to its own table.
Source: [ai-architecture.mmd](diagrams/ai-architecture.mmd).

```mermaid
flowchart LR
    subgraph core["Rule-based system (unchanged)"]
        market["Market data"] --> formulas["Formulas and rules"]
        formulas --> picks[("weekly_picks, daily_picks")]
        formulas --> analysis["Analysis, gate, paper tracking"]
    end

    subgraph ai["app/ai module (advisory, read-only)"]
        facts["data: gather facts"]
        review["rules and service: prompts, checks"]
        client["llm: Gemini client"]
        store[("ai_reviews, daily_ai_reviews")]
    end

    sources["Yahoo: prices, financials, headlines"]
    model["Gemini free tier"]
    ui["AI Review on Weekly Picks, Daily Picks and Analyze"]

    picks -- "read only" --> facts
    analysis -- "Your Rules, read only" --> facts
    sources --> facts
    facts --> review
    review --> client
    client <--> model
    review --> store
    store --> ui
```

Flow of the top 10 review. Source: [ai-top10-review.mmd](diagrams/ai-top10-review.mmd).

```mermaid
sequenceDiagram
    actor User
    participant Page as Weekly Picks page
    participant API as Backend
    participant Job as Weekly job
    participant AI as Gemini
    participant DB as Database

    Note over Job,DB: Automatic, after picks are generated
    Job->>DB: Read the latest week's picks
    loop Each of the 10 not yet reviewed
        Job->>Job: Work out Your Rules from the formulas
        Job->>AI: Facts for one pick and the allowed strategies
        AI-->>Job: JSON opinion
        Job->>DB: Save to ai_reviews (auto)
    end
    Job->>AI: The reviews, to compare
    Job->>DB: Save the comparison

    Note over User,DB: On demand, up to 30 ticker reviews a day
    User->>Page: Review Top 10 Now
    Page->>API: POST /api/v1/ai/top-picks
    API-->>Page: 202 accepted
    API->>AI: Same steps, in the background
    API->>DB: Save to ai_reviews (manual)
    loop While running
        Page->>API: GET /api/v1/ai/top-picks
        API-->>Page: Progress and saved reviews
    end
```

## Module boundary

Source: [ai-module.mmd](diagrams/ai-module.mmd).

```mermaid
flowchart LR
    core["Existing app: data, domain rules, endpoints"]
    subgraph ai["AI module"]
        be["backend/app/ai"]
        fe["frontend/src/features/ai"]
    end
    wiring["Plug-in lines: router, models, PicksPage, AnalyzePage, weekly script"]

    be -- "may read" --> core
    wiring --> be
    wiring --> fe
    fe -- "/api/v1/ai" --> be
    core -. "must not import" .-x be
```

## Module layout

The AI layer is its own module in the backend and the frontend, grouped by feature. This is the one
exception to the group-by-layer convention; the layers stay as separate files inside it.

| Path | Holds |
|---|---|
| `backend/app/ai/router.py` | `/api/v1/ai/*` |
| `backend/app/ai/rules.py` | Prompts, output shapes, checks (pure) |
| `backend/app/ai/data.py`, `service.py` | Gathering facts, running a review |
| `backend/app/ai/trade.py` | A pick's contract: its legs, per-share figures and whether it has changed (pure) |
| `backend/app/ai/ranking.py` | "Your Rules": reads the Analyze ranking and gate, without account data |
| `backend/app/ai/llm.py`, `config.py` | Model client and AI settings |
| `backend/app/ai/model.py`, `repository.py` | The `ai_reviews` and `daily_ai_reviews` tables |
| `backend/tests/ai/` | Its tests |
| `frontend/src/features/ai/` | Panel, API calls, hooks, types, test |

**Rule:** `ai` may read from the rest of the app; nothing else may import it. The exceptions are the
lines that plug it in: the route (`api/v1/router.py`), the table (`models/__init__.py`), the panel
and per-ticker view (`PicksPage.tsx`, `AnalyzePage.tsx`) and the weekly script.

**To remove it:** delete the two folders, those lines, the weekly step and script, the `GEMINI_API_KEY`
entries and the pruning rule, then run `025_ai_reviews_down.sql`.

This is separation of code, not a security boundary: the module runs in the backend process with the same
database access.

## Where the other parts of the repo stand

- **Alpha:** no AI code and no changes. It decides the picks as before; the AI reads the published
  `weekly_picks` (or `daily_picks`) afterwards.
- **Database:** one additive migration, `025_ai_reviews.sql` with `025_ai_reviews_down.sql`. No existing table
  changes. Signed-in users can read the table; only the backend and the scheduler write it.

## Data

The daily list is reviewed the same way (`?list=daily`, `review_picks.py --daily`) into
`daily_ai_reviews` (migration 028), which has `pick_date` in place of the week. Both lists share the daily
limit on manual reviews. The diagrams show the weekly run; the daily one differs in these names and in
what follows.

- **Entry timing:** a pick with a `pick_date` adds `today_signals` to the facts, and the model is asked for
  `entry` (`rules.DAILY_SYSTEM`). `rules.entry_advice` sets the final value in code.
- **Changes:** `GET ...?list=daily` compares each review with the ticker's last one from an earlier day
  (`rules.changes`). The model is not shown its earlier verdict.
- **Reuse:** `service._reuse` copies the last review in the automatic job only (FR-1393). The copy keeps the
  `input` and `model` of the request that was made, and `output.carried_from` holds its day.
- **Slack:** `review_picks.py --daily` sends the brief with `notify` from `generate_daily_picks.py`
  (`SLACK_WEBHOOK`). Model text is escaped so it cannot mention or link.

One table, `ai_reviews` (migration 025): one row per pick review and one per comparison, never updated.
It holds the run, source (`auto` or `manual`), week, symbol, model, prompt version, the facts, the
output, verdict and error. `input` is what the model was sent, plus `your_rules`, which it is not
(`rules.NOT_SENT`). Rows older than 365 days are pruned. The output also holds `score`, `risk_tags`,
`suggestion` (the AI's strategy, why, what would change it) and `your_rules` (the formula ranking); code
sets the last and overrides a suggestion that the pause or downtrend rules do not
allow. A failed review has a NULL `output`; rows written before 2026-12-30 may hold JSON `null` there.

`ai/ranking.py` calls private functions of `services/analysis.py` so that "Your Rules" matches the
Analyze page. A change there must keep `tests/ai` passing. The news flags come from `symbol_flags`
(read only). The model is asked for a fixed JSON shape (`responseFormat`); if the request is refused (400)
it is sent again without it, and code checks the answer either way. The weekly job runs without FastAPI or
SQLAlchemy, so what `ranking.py` imports must not load them at module level; check with
`cd scheduler; uv run pytest tests -q`.

## API

| Method and path | Does |
|---|---|
| `GET /api/v1/ai/top-picks` | Latest reviews of the ten (marked `outdated` if the contract changed), comparison, progress and `unreviewed` picks; `others` are reviews asked for outside the ten, named in `top_symbols`; applies current news flags |
| `POST /api/v1/ai/top-picks` | Reviews the first ten picks with a contract: `202`; `503` without a key; `409` if running or none has a contract; `429` over 30 ticker reviews a day |
| `POST /api/v1/ai/top-picks/{symbol}` | Reviews one pick with a contract; one of the ten is compared again: `404` if the ticker has no such pick |

## Setup

1. Create a free key at [AI Studio](https://aistudio.google.com).
2. Apply `database/migrations/025_ai_reviews.sql` in the Supabase SQL Editor.
   Or run the `database-migrate` workflow with `target` = `025_ai_reviews.sql`. It runs by itself only on
   a push to `main`, so merging into `develop` does not apply it.
3. Add `GEMINI_API_KEY` to the GitHub repository secrets (weekly run) and to Render (button).
   Optional: the `AI_MODEL` repository variable and Render setting.
4. Locally, set `GEMINI_API_KEY` in `backend/.env`.

Without the key the AI layer is off.

## Verification

- Automated (no network): `backend/tests/ai/`,
  `scheduler/tests/test_review_picks.py`, `frontend/src/features/ai/AiTopPicksPanel.test.tsx`.
- Run live locally on 2026-12-29 (prompt version 2): two reviews answered, the rest failed (503, and 429
  for the free limit). Prompt versions 3 and 4 have not produced a live answer.
- Still to do: compare every figure with the page, and judge the answers on 10 trades.

## Limits to keep in mind

- A verdict is an opinion. Nothing shows yet that it improves results.
- Free data has gaps: no earnings call transcripts or analyst research, headlines only, no company
  financials for ETFs.
- The check on figures is a warning, not proof: a wrong figure that matches another input value passes,
  and a sum the model worked out itself is flagged.
- Headlines are filtered by company name and ticker, so one that uses another name is left out.
- SEC filings give a type and a broad subject, not what the filing says.
- A run started by the button is lost if the backend restarts; saved reviews stay.
