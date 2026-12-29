# AI: Business View, Rules and Requirements

[AI documentation index](README.md)

## Business view

**Problem.** The formulas rank picks on a few measurable signals. They do not read the company's financial
statements or news, or argue against their own result.

**Goal.** Help the user decide which of the best-ranked picks to look at first and which to skip.

**User.** One person (personal use), reviewing picks after Friday's run and before entering trades.

| The user wants to... | Feature |
|---|---|
| know the case for and against each top pick | Top 10 review (FR-1300, FR-1310) |
| see which picks look strongest and which share a risk | Comparison (FR-1320) |
| get it without asking, and refresh it when prices move | Weekly and on demand (FR-1330) |
| keep their own analysis untouched | Separate panel (FR-1340, BR-130) |
| learn whether the AI is worth listening to | Accuracy tracking (FR-1370) |

**Success measure.** After 30 closed paper trades, picks the AI marked `avoid` do worse than those it
marked `support`. If they do not, the review adds reading time and no value.

**Out of scope.** Placing or blocking trades, changing ranks, price forecasts, chat.

## Business rules (BR-130 to BR-137)

| BR | Rule | How it is enforced |
|---|------|--------------------|
| 130 | Advisory only. It never changes a score, rank, pick, trade, gate result or setting. | It writes only to `ai_reviews`; a test compares every other table before and after a review |
| 131 | One-way flow. Formula, rule, screener and paper-tracking code never imports AI code. | `backend/tests/ai/test_isolation.py` |
| 132 | It never supplies data. The app fetches the facts; the model only analyses them. | Input built by `ai/data.py`; numbers not in the input are flagged on screen |
| 133 | It cannot act. No tools, no database access, text output only. | `ai/llm.py` sends no tools |
| 134 | A change to the current implementation because of an AI result needs the user's confirmation first. | Working rule |
| 135 | No account size, holdings, dollar amounts or user details are sent to a free-tier provider. | Input holds market data and the screener's picks only |
| 136 | A failure of the AI leaves the rest of the app as it was. | Errors are stored per pick; the weekly step is `continue-on-error` |
| 137 | Only reviews made before the paper trade opens count towards AI accuracy. | Saved with `source = auto`; the comparison is not built yet |

Also: headlines are untrusted text. Links come only from the fetched list and unknown headline ids are
dropped.

These tests catch accidental coupling, not a deliberate edit of both code and tests.

## Functional requirements (FR-1300 to FR-1380)

- **FR-1300**: Review each of the top 10 weekly picks separately, using financials, technicals, valuation, events and headlines fetched by the app.
- **FR-1310**: Each review gives a verdict (support, caution, avoid), bull and bear case, risks and missing data.
- **FR-1320**: Compare the reviewed picks: strongest, weakest and shared risks.
- **FR-1330**: Run the review automatically each week and on demand (at most 30 ticker reviews a day).
- **FR-1340**: Show AI output in its own section at the top of Weekly Picks, collapsed until expanded. The pick order does not change. A ticker's own AI review also shows on its pick card and, below the market gate, on its Analyze page, where the headlines stay visible inside the AI review and the analysis expands on request.
- **FR-1350**: Review a single ticker from the Analyze page.
- **FR-1360**: Summarise news and suggest a news flag that only the user can set.
- **FR-1370**: Compare verdicts with paper-trade results.
- **FR-1380**: Review the open portfolio weekly, only when switched on.

## Implementation status

Added 2026-12-29. Not yet run against the live model.

| Requirement | Status |
|---|---|
| **FR-1300–1340** Top 10 review, comparison, weekly and on demand, separate panel | Built; needs `GEMINI_API_KEY` (migration 025 applied 2026-12-29) |
| **FR-1350** Single-ticker review | Planned |
| **FR-1360** News summary and flag suggestion | Partial: headlines feed the pick review; no flag suggestion |
| **FR-1370** Accuracy against paper trades | Partial: verdicts are stored; no comparison yet |
| **FR-1380** Portfolio review | Planned, off by default |
| **BR-130–137** AI advisory rules | Built |
