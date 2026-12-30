# AI: Plan, Provider and Cost

[AI documentation index](README.md)

## Provider and cost

- **Google Gemini, free tier**, model `gemini-3.8-flash` (setting `AI_MODEL`). Chosen 2026-12-29 ("free model for now").
- Free-tier rate limits are not published per model: check them in AI Studio. A top 10 run is up to 11
  requests.
- On the free tier Google may use prompts and replies to improve its products, with human review.
- Google Search grounding is not used: not offered free for current text models, and results may generally not be stored.
- A paid model can be added later by implementing the `LLM` protocol in `ai/llm.py`; record it in
  [the cost model](../BUSINESS/03-FINANCIAL-MODEL.md).

## Feature plan

| # | Feature | Status |
|---|---------|--------|
| 1 | **Top 10 weekly picks review**: one review per pick with a contract, with Your Rules and AI View, then a comparison; weekly and on a button | Built |
| 2 | **Single-ticker review** on the Analyze page: explain and challenge | Planned |
| 3 | **News and catalyst research**: may suggest a news flag; the user sets it (BR-021) | Headlines feed feature 1; the flag suggestion is planned |
| 4 | **Accuracy tracking**: compare verdicts, scores and risk tags with paper-trade results | All three are stored; the comparison is planned |
| 5 | **Weekly portfolio review** | Planned, off by default |

### Top 10 review (built)

- **Which picks:** the first 10 that have a contract, in Weekly Picks page order (confidence, then
  expected value). Picks without one are not reviewed: there is no trade to judge, and the card says why
  there is no contract.
- **Input per pick:**
  - The pick and its contract, without the screener's confidence, option score or expected value.
  - Figures worked out by code, per share: days to expiry, cushion to each sold strike, breakevens, maximum
    profit and loss, return on risk, and whether earnings or ex-dividend fall before expiry.
  - Bid, ask and open interest of each leg (Yahoo quotes no bid or ask after the close).
  - Market: regime, VIX, SPY against its 200-day average, its trend and returns.
  - Price and technicals, implied and realised volatility, company metrics, valuation (without a sector P/E).
  - Key financial statement rows, 4 years and 4 quarters.
  - SEC filings of the last 120 days (type and subject, from Yahoo), earnings and ex-dividend dates.
  - Up to 8 headlines that name the company.
  - Why new trades are paused, when they are.
- **Not sent:** the Your Rules ranking, so the AI View is its own.
- **Output per pick:** verdict (`support`, `caution`, `avoid`), score from 1 to 10, risk tags from a fixed
  list, summary, business health, contract view, bull case, bear case, risks, missing data, headlines used,
  and the AI's suggestion (strategy, why, what would change its view).
- **Your Rules:** the Analyze ranking and pause state, stored with each review. It uses the Settings regime
  weights but no account size or holdings, so account and correlation pauses show only on the Analyze page,
  which uses today's live ranking. Reviews made before this have neither line until they are run again.
- **Comparison:** strongest, weakest, shared risks, across the trades reviewed. It is made again after any
  new review, and hidden once a trade it compared has changed.
- **Out of date:** a review of a contract the pick no longer has is marked "Contract Changed Since This
  Review" and reviewed again by the next run.
- **News flag:** a flagged ticker is paused in Your Rules and AI View, including flags set after its review.
- **Failures:** a failed pick is tried once more after the others. A used-up free limit ends the run at
  once. If some are still missing, the button reviews only those. Each ticker shows its newest successful
  review of the week.
- **When:** after `generate_picks.py` in `weekly.yml` (`source = auto`); "Review Top 10 Now" on the page or
  "Run AI Review" on a card (`source = manual`, 30 ticker reviews a day). The Saturday rerun reviews what
  failed or has a new contract. The weekly step is stopped after 12 minutes.
- **Screen:** "AI Review: Top 10" at the top of Weekly Picks, collapsed until expanded; each row also
  shows "Your Rules" and "AI View". A pick card shows the two lines, with the rest behind "Show Full
  Review" / "Hide Full Review". The Analyze page also shows the reasons and headlines. All states:
  [What the user sees](BUSINESS.md#what-the-user-sees).
- **Code:** see [Module layout](DESIGN.md#module-layout); weekly step `scheduler/scripts/review_picks.py`, migration
  `025_ai_reviews.sql`.

### Daily list (built)

The same review of the top 10 daily picks after each publish (`review_picks.py --daily`, migration 028),
plus entry timing, changes since the last review, reuse of unchanged reviews and a Slack brief
(FR-1391–1394). Not yet run against the live model.

### Single-ticker review (planned)

A button on the Analyze page. The server takes its own analysis signals; the trades shown on the page are
sent with the request and used only as AI input, so the existing trade-building code does not move.

### Accuracy tracking (planned)

Only `auto` reviews count, since they are made before the paper trade opens (BR-121). Match on the same
contract (`input.pick`), compare reviews of one `prompt_version`, and show results by verdict, score and
risk tag on Recommendation History once there are 30 closed trades. The verdict never gates or reranks
unless the user asks for that change.

### Portfolio review (planned)

Would send holdings (symbols, strategies, days to expiry, percentage weights, no amounts) to the provider.
Off by default because of BR-135; needs the user's confirmation before it is built.
