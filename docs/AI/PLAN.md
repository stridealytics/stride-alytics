# AI: Plan, Provider and Cost

[AI documentation index](README.md)

## Provider and cost

- **Google Gemini, free tier**, model `gemini-3.8-flash` (setting `AI_MODEL`). Chosen 2026-12-29 ("free model for now").
- Free-tier rate limits are not published per model: check them in AI Studio. A top 10 run is 11 requests.
- On the free tier Google may use prompts and replies to improve its products, with human review.
- Google Search grounding is not used: not offered free for current text models, and results may generally not be stored.
- A paid model can be added later by implementing the `LLM` protocol in `ai/llm.py`; record it in
  [the cost model](../BUSINESS/03-FINANCIAL-MODEL.md).

## Feature plan

| # | Feature | Status |
|---|---------|--------|
| 1 | **Top 10 weekly picks review**: one review per pick with Your Rules and AI View, then a comparison; weekly and on a button | Built; AI View not yet seen from the live model |
| 2 | **Single-ticker review** on the Analyze page: explain and challenge | Planned |
| 3 | **News and catalyst research**: may suggest a news flag; the user sets it (BR-021) | Headlines feed feature 1; the flag suggestion is planned |
| 4 | **Accuracy tracking**: compare verdicts with paper-trade results | Verdicts are stored; the comparison is planned |
| 5 | **Weekly portfolio review** | Planned, off by default |

### Top 10 review (built)

- **Which picks:** the first 10 in Weekly Picks page order (confidence, then expected value). Picks outside
  the 10 are not reviewed.
- **Input per pick:** the pick and its contract, price and technicals, implied and realised volatility,
  company metrics, valuation (without a sector P/E), up to 4 years of key financial statement rows,
  earnings and ex-dividend dates, up to 8 headlines. Missing items are left out.
- **Output per pick:** verdict (`support`, `caution`, `avoid`), summary, business health, contract view,
  bull case, bear case, risks, missing data, headlines used, and the AI's suggestion (strategy, why, what
  would change its view).
- **Your Rules:** the Analyze ranking and pause state, stored with each review. It uses the Settings regime
  weights but no account size or holdings, so account and correlation pauses show only on the Analyze page,
  which uses today's live ranking. Reviews made before this have neither line until they are run again.
- **Comparison:** strongest, weakest, shared risks.
- **Failures:** a failed pick is tried once more after the others. If some are still missing, the button
  reviews only those (it still counts as one of the daily runs). Each ticker shows its newest successful
  review of the week.
- **When:** after `generate_picks.py` in `weekly.yml` (`source = auto`); "Review Top 10 Now" on the page or
  "Run AI Review" on a failed card (`source = manual`, 30 ticker reviews a day). The Saturday rerun retries only failed picks.
- **Screen:** "AI Review: Top 10" at the top of Weekly Picks, collapsed until expanded; each row also
  shows "Your Rules" and "AI View". A pick card shows the two lines, with the rest behind "Show Full
  Review" / "Hide Full Review". The Analyze page also shows the reasons and headlines. All states:
  [What the user sees](BUSINESS.md#what-the-user-sees).
- **Code:** see [Module layout](DESIGN.md#module-layout); weekly step `scheduler/scripts/review_picks.py`, migration
  `025_ai_reviews.sql`.

### Single-ticker review (planned)

A button on the Analyze page. The server takes its own analysis signals; the trades shown on the page are
sent with the request and used only as AI input, so the existing trade-building code does not move.

### Accuracy tracking (planned)

Only `auto` reviews count, since they are made before the paper trade opens (BR-121). Show results by
verdict on Recommendation History once there are 30 closed trades. The verdict never gates or reranks
unless the user asks for that change.

### Portfolio review (planned)

Would send holdings (symbols, strategies, days to expiry, percentage weights, no amounts) to the provider.
Off by default because of BR-135; needs the user's confirmation before it is built.
