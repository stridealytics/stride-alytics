# StrideAlytics Frontend — UI & Engineering Agent Rules (`CLAUDE.md` / `.github/copilot-instructions.md`)

> Place this file at `CLAUDE.md` (and/or `.github/copilot-instructions.md`) in your `stride-alytics-frontend` repository root so **Claude Code** and **GitHub Copilot** follow the same UI, financial-data, and performance standards.

---

## 1. Project & Tech Stack Context

- **Product:** StrideAlytics — stock & options analytics dashboard (Ticker Analysis, Market Gate alerts, Exit Alerts, Weekly Picks, Active Holdings, Strategy Matrix).
- **Runtime & Build:** Node `>=24.0.0`, Vite `8.0.16`, TypeScript `5.7.2` (strict mode).
- **UI & Styling:** React `19.2.4`, Tailwind CSS `4.3.1` (`@tailwindcss/postcss`), `lucide-react` `0.577.0`, `clsx` `2.1.1`.
- **Charts & Forms:** Recharts `3.11.1`, React Hook Form `7.54.2`, Zod `4.6.7`, `react-hot-toast` `2.5.1`.
- **State & Routing:** TanStack Query `5.101.0` (server state), Zustand `5.0.11` (client UI state), React Router `7.1.1`.
- **Testing & Quality:** Vitest `5.1.1`, React Testing Library `16.3.3`, ESLint `10.15.0` (`@eslint-react/eslint-plugin`, `eslint-plugin-react-hooks`).

---

## 2. Installed Agent Skills & Setup Checklist

### Install Commands
```bash
# 1. Open Analytics design language & Tailwind v4 CSS tokens
npx getopen-design skill
npx getopen-design tokens

# 2. Financial & options UI correctness patterns + personas
npx mdskills install rgourley/financial-ui-patterns

# 3. Impeccable audit, layout & live browser refinement
npx impeccable install

# 4. Vercel React & Vite performance best practices
npx skills add vercel-labs/agent-skills --skill react-best-practices
```

### One-Time Initialization Steps
1. **Reload / Restart** Claude Code and/or VS Code (GitHub Copilot) after running the install commands so skills and hooks register.
2. **Accept the Impeccable design hook** during setup so UI edits are automatically checked for layout and slop anti-patterns.
3. **Bootstrap project docs** in your agent:
   - Run `/impeccable init` once to generate `PRODUCT.md`.
   - Run `/impeccable document` once to capture StrideAlytics' existing design system in `DESIGN.md`.
4. **Lock in one Financial UI persona:** Use `api-dashboard` (crisp light-stage analytics) or `tasty-pro` (options chains, IV rank, and multi-leg risk cards) alongside the mandatory `financial-ui-patterns` base rules. Do not mix conflicting personas on the same screen.
5. **Verify Husky monorepo hook:** Confirm `"prepare": "cd .. && husky"` in `package.json` points to your actual `.git` root directory.

---

## 3. Visual Architecture & Surface Hierarchy (`oa-design`)

- **Stage & Surface Contrast:** Keep a quiet neutral canvas (`--bg`) beneath crisp elevated card surfaces (`--surface`) with subtle 1px borders (`--border`) instead of heavy drop shadows or nested card-in-card wrappers.
- **Top Navigation (`TabBar`):** Keep primary workflow tabs scannable and consistent across routes (*Home, Exit Alerts, Weekly Picks, Analyze Ticker, Active Holdings, Strategy Matrix*).
- **Market Gate Banner (`NoticeStrip`):** Display regime warnings (e.g., SPY below 200-day SMA downtrend gate) prominently above trade actions with clear status contrast and plain-English explanation.
- **No Generic "AI Slop":** Avoid decorative icon tiles on every card header, arbitrary rainbow gradients, or cramped multi-column grids that clip on mobile viewports.

---

## 4. Financial & Options Data Rules (`financial-ui-patterns`)

- **Tabular Numerals Everywhere:** Apply `tabular-nums` (`font-variant-numeric: tabular-nums`) to **all** prices, dollar amounts, percentages, P&L figures, strikes, expirations, option Greeks ($\Delta, \Gamma, \Theta, 	ext{Vega}$), IV rank, technical indicators (`SMA 20/50/200`, `RSI`, `MACD`, `ADX`, `ATR`), and table columns so digits never jitter on updates.
- **Explicit Sign & Magnitude-Aware Formatting:**
  - Always prefix positive deltas/returns with `+` (e.g., `+1.24%`, `+$340.00`) and negative values with `-` (e.g., `-3.80%`).
  - Use explicit null/missing states (`—`) rather than rendering `0.00` or `NaN` when market data is unavailable.
  - Format equity/option prices with 2 decimals (`$142.30`), sub-dollar contracts with 3–4 decimals when needed, and percentages/Greeks to consistent fixed precision per column.
- **Color-Blind-Safe Semantic States:**
  - Never rely on green/red hue alone to communicate gain/loss or bullish/bearish state. Always pair color with directional signs (`+`/`-`), icons/arrows, or text badges (`Bullish`, `Bearish`, `Mixed Trend`, `Paused`).
  - Use semantic CSS variables (`--gain`, `--loss`, `--warn`, `--neutral`) rather than hard-coded raw palette classes scattered across JSX.
- **Data Freshness & Staleness:** Show clear timestamps or market-session status (`Live`, `As of Dec 11`, `Delayed`) near quote headers and disable or warn on trade actions when the market gate or data feed is stale.

---

## 5. React 19, Tailwind v4 & Recharts Guardrails

### Tailwind CSS v4 (`@tailwindcss/postcss` `^4.3.1`)
- Define semantic colors, surface tokens, spacing, and font families inside CSS `@theme` blocks rather than legacy JS config patterns.
- **Never construct dynamic Tailwind class names via string interpolation** (e.g., `` `bg-${status}-500/10` ``)—Tailwind v4's scanner will strip them. Map status values to complete static class strings.

### Recharts (`^3.11.1`) & React 19 (`^19.2.4`)
- Memoize custom `<Tooltip />` components, axis tick formatters, and chart data transformations (`useMemo`) so pointer hover/scrubbing does not re-render parent ticker or holdings cards.
- Give every chart container an explicit min-height (e.g., `min-h-[240px]`) so responsive containers never collapse to `0px` height inside flex/grid parents.
- Import individual icons directly from `lucide-react` rather than wildcard namespace imports.

### Data Fetching & Forms (`@tanstack/react-query` v5, `react-hook-form` + `zod` v4)
- Co-locate query keys and stale times by ticker/timeframe; avoid sequential request waterfalls when loading ticker overview, technicals, relative strength, and holdings.
- Validate all screener filters, alert thresholds, and strategy inputs with Zod v4 schemas before submission.

---

## 6. Workflow & Verification Commands

Work on **one view or component at a time** (e.g., *Analyze Ticker* or *Strategy Matrix*) and run these checks before finishing any UI task:

```bash
# 1. TypeScript + ESLint verification
npm run verify

# 2. Unit & component tests (Vitest + React Testing Library)
npm run test

# 3. Static anti-slop & layout detector scan
npx impeccable detect src/
```

### Targeted Agent Review Commands
- `/impeccable critique <component-or-route>` — Scored UX & visual hierarchy review before making edits.
- `/impeccable layout <component-or-route>` — Fix spacing rhythm, alignment, and card density.
- `/impeccable adapt <component-or-route>` — Ensure dense technicals and options tables adapt cleanly between desktop and mobile viewports.
- `/impeccable audit <component-or-route>` — Accessibility, contrast, responsive, and performance audit prior to shipping.
