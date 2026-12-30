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
| 130 | Advisory only. It never changes a score, rank, pick, trade, gate result or setting. | It writes only to `ai_reviews` and `daily_ai_reviews`; a test compares every other table before and after a review |
| 131 | One-way flow. Formula, rule, screener and paper-tracking code never imports AI code. | `backend/tests/ai/test_isolation.py` |
| 132 | It never supplies data. The app fetches the facts and does the sums; the model only analyses them. | Input built by `ai/data.py` and `ai/trade.py`; numbers not in the input are flagged on screen |
| 133 | It cannot act. No tools, no database access, text output only. | `ai/llm.py` sends no tools |
| 134 | A change to the current implementation because of an AI result needs the user's confirmation first. | Working rule |
| 135 | No account size, holdings, dollar amounts or user details are sent to a free-tier provider. | Input holds market data and the screener's picks only |
| 136 | A failure of the AI leaves the rest of the app as it was. | Errors are stored per pick; the weekly and daily steps are `continue-on-error` |
| 137 | Only reviews made before the paper trade opens count towards AI accuracy. | Saved with `source = auto`; the comparison is not built yet |

**Your Rules and AI View.** Each review shows the formula ranking ("Your Rules", set by code) beside the
model's own choice ("AI View"). The model is not shown the ranking, the screener's confidence or its option
score. A news flag pauses both (BR-021). The model may choose only Cash-Secured Put, Put or Call Credit Spread,
Iron Condor, Butterfly, Jade Lizard, Poor Man's Covered Call, Bull Call or Bear Put Debit Spread, or
Wait: never a short strangle or a naked call. While new trades are paused both say Wait; in a downtrend
SPY, QQQ and IWM allow only the Call Credit Spread or Wait. A choice outside the ranking is marked as
not scored by your rules. It gives no strikes, and it changes nothing (BR-130).

Also: headlines are untrusted text. Links come only from the fetched list and unknown headline ids are
dropped.

These tests catch accidental coupling, not a deliberate edit of both code and tests.

## Functional requirements (FR-1300 to FR-1394)

- **FR-1300**: Review separately each of the first 10 weekly picks, and of the first 10 daily picks, that have a contract, using trade figures, quotes, market context, financials, technicals, valuation, events, filings and headlines fetched by the app. A changed contract is reviewed again.
- **FR-1310**: Each review gives a verdict (support, caution, avoid), a score from 1 to 10, risk tags, bull and bear case, risks and missing data.
- **FR-1320**: Compare the reviewed trades: strongest, weakest and shared risks.
- **FR-1330**: Run the review automatically each week, and after each daily publish, and on demand (at most 30 manual ticker reviews a day across both lists).
- **FR-1340**: Show AI output apart from the formula results: "AI Review: Top 10" at the top of Weekly Picks, collapsed until expanded, and each ticker's own "AI Review" at the foot of its pick card (above Check Gate) and on the Analyze page. Headlines sit inside the review. The pick order does not change. A failed ticker shows "Failed" with "Run AI Review". A card without a review says why, and every card whose pick has a contract offers "Run AI Review", inside the Top 10 or not (within the daily limit). The comparison and the automatic run cover only the Top 10.
- **FR-1346**: Show the AI's summary under the verdict, always visible, in a box of the verdict's colour.
- **FR-1345**: Show "Your Rules" and "AI View" together on the pick card, the Analyze page and the top 10
  panel, with why and what would change the AI's view.
- **FR-1350**: Review a single ticker from the Analyze page.
- **FR-1360**: Summarise news and suggest a news flag that only the user can set.
- **FR-1370**: Compare verdicts with paper-trade results.
- **FR-1380**: Review the open portfolio weekly, only when switched on.

Daily list only:

- **FR-1391**: Say **Enter Today** or **Wait** with a reason. The model is given today's price move,
  volatility change, new or repeat, days listed and the app's Wait flag, not the daily score. Paused
  trades, a Wait flag and an Avoid verdict mean Wait, whatever the model answered.
- **FR-1392**: Show what changed since the ticker's last review (verdict, score, risk tags), worked out
  by code from reviews of the two weeks before.
- **FR-1393**: To save the free limit, the automatic run copies the last review without asking the model
  when all of these hold: same contract, prompt version, allowed strategies and earnings date; the price
  within 2% of the price the model saw; no Wait flag then or today; asked at most 3 days ago. An unchanged
  set of copies keeps its comparison. Manual runs always ask. A copy does not see headlines published
  after the model was asked.
- **FR-1394**: After the automatic run, send one Slack message with Enter Today, Wait, verdict changes,
  strongest, weakest and the comparison summary. Sent only when something new was reviewed.

## What the user sees

| Situation | Where it shows |
|---|---|
| The AI's verdict on a pick with a contract | Badge: **Support**, **Caution** or **Avoid** |
| The pick has no contract | "No AI Review: No Contract"; the card also says why there is no contract |
| One of the Top 10 without a review | "No AI Review: Not Reviewed Yet", with **Run AI Review** |
| A pick with a contract outside the Top 10 | "Not In The Top 10", with **Run AI Review** |
| The contract changed after the review | "Contract Changed Since This Review", with **Run AI Review** |
| Daily: whether to open the trade now | **Enter Today** or **Wait**, with the reason |
| Daily: the verdict, score or risks moved | "Since Dec 29: Support → Avoid · Score 7 → 4 · New Risks: News" |
| Daily: the review was copied from an earlier day | "Reviewed Dec 29", with **Run AI Review** on the card |
| A reviewed trade | **Score n/10** beside the verdict, and **Risk Tags** in the full review |
| The review failed | Badge: **Failed**, the reason, and **Run AI Review** |
| AI View matches the top ranked strategy | **Agrees** |
| AI View is ranked, but not first | **Differs** |
| AI View is not in the ranking | **Not In Your Ranking**, with "Not scored by your rules" |
| The AI chooses not to trade | **AI View: Wait** |
| New trades are paused | **Your Rules: Wait (New Trades Are Paused)**, and AI View says Wait |
| The ranking could not be worked out | "No suggestion: the strategy ranking could not be worked out." |
| The review was made before Your Rules existed | "Run the review again to see Your Rules and AI View." |

The badge judges the pick; Wait, Paused, Agrees and Differs belong to the two recommendation lines.
Cash-Secured Put, the two credit spreads and Iron Condor link to "See Live Trade"; Butterfly, Jade
Lizard and Poor Man's Covered Call link to their guide; the two debit spreads show the name only.

## Implementation status

Added 2026-12-29. Not yet run against the live model.

| Requirement | Status |
|---|---|
| **FR-1300–1340** Top 10 review, comparison, weekly and on demand, separate panel | Built; run locally 2026-12-29 (migration 025 applied). Changes of 2026-12-30 not yet run live |
| **FR-1345** Your Rules and AI View | Built |
| **FR-1350** Single-ticker review | Planned |
| **FR-1360** News summary and flag suggestion | Partial: headlines feed the pick review; no flag suggestion |
| **FR-1370** Accuracy against paper trades | Partial: verdicts are stored; no comparison yet |
| **FR-1380** Portfolio review | Planned, off by default |
| **FR-1391–1394** Daily entry timing, changes, reuse, Slack brief | Built 2026-12-30 (migrations 026–028 applied); not yet run live |
| **BR-130–137** AI advisory rules | Built |
