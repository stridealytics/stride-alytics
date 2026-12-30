# AI Documentation

Everything about the AI / LLM features. Last updated 2026-12-29.

Give a second opinion on what the rule-based system has already produced: explain it, challenge it, and
research the companies behind it. The formulas decide, the AI comments, and only the user changes anything.

| Document | Read it for |
|---|---|
| [BUSINESS.md](BUSINESS.md) | Why, business rules BR-130 to BR-137, requirements and their status |
| [DESIGN.md](DESIGN.md) | Architecture and diagrams, module layout, data, API, setup, tests, limits |
| [PLAN.md](PLAN.md) | What is built and what is next, provider and cost |

**Code:** `backend/app/ai/`, `frontend/src/features/ai/`. **State (2026-12-30):** prompt version 3 (scores,
risk tags, fuller facts, trades only) is built and tested with a stand-in model, not yet judged on live
answers. No weekly (`auto`) review is stored yet; production needs `GEMINI_API_KEY`.

## Related documents elsewhere

| Topic | Where |
|-------|-------|
| Trade, gate and paper-tracking rules (BR-021, BR-117, BR-121) | [Business rules](../BUSINESS/02-BUSINESS-RULES.md) |
| How picks are chosen | [Alpha business logic](../BUSINESS/ALPHA_BUSINESS_LOGIC.md) |
| Endpoint layering | [API flow](../TECHNICAL/RULES/api-flow/API-FLOW.md) |
| Migrations | [Database migrations](../TECHNICAL/RULES/database/DATABASE-MIGRATIONS.md) |
| Ticker analysis design | [Review plan](../TODO/TICKER-ANALYSIS-REVIEW-PLAN.md) |
| Free-tier limits | [Cost model](../BUSINESS/03-FINANCIAL-MODEL.md) |
