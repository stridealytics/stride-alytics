import { type ReactNode, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, ExternalLink } from "lucide-react";

import { useMasterGate } from "../hooks/queries";
import type { RegimeState } from "../types";

import { Card, PageHeader } from "../components/ui";
import { classNames } from "../utils";
import { PickTradeCard } from "./PickTradeCard";
import { StrategyLiveTrade, StrategyTickerHeader } from "./StrategyLiveTrade";

type Availability = "available" | "limited" | "blocked";

interface RegimeCell {
  availability: Availability;
  note: string;
}

interface SampleLeg {
  action: "Sell" | "Buy";
  contract: string;
  price: string;
}

interface StrategyDef {
  slug: string;
  name: string;
  tagline: string;
  description: string;
  structure: string;
  legs: SampleLeg[];
  isDebit?: boolean;
  sample: {
    underlying: string;
    underlyingPrice: string;
    credit?: string;
    maxProfit: string;
    maxLoss: string;
    breakeven: string;
    note?: string;
  };
  regimes: Record<"DEFENSIVE" | "NORMAL" | "GROWTH", RegimeCell>;
  layers: string[];
  bands: string[];
  tip: string;
}

const STRATEGIES: StrategyDef[] = [
  {
    slug: "poor-mans-covered-call",
    name: "Poor Man's Covered Call (PMCC)",
    tagline: "Buy a deep ITM LEAPS call, sell near-term calls against it for income.",
    isDebit: true,
    description:
      "Buy a deep in-the-money LEAPS call (high delta, 1–2 years out) as a low-cost substitute for 100 shares, then sell short-dated OTM calls against it each month to collect premium. The LEAPS is your synthetic stock position; the short call is the income leg. Because you buy the LEAPS, this is a debit strategy — IV Rank should be LOW (< 40) when entering so you don't overpay for the long leg.",
    structure: "Buy 1× deep ITM LEAPS call (delta 0.70–0.85, DTE 365–730)  +  Sell 1× near-term OTM call (delta 0.20–0.30, DTE 30–45)",
    legs: [
      { action: "Buy",  contract: "AAPL 155C Jan 2027 (LEAPS, ~0.80Δ)", price: "$44.00" },
      { action: "Sell", contract: "AAPL 200C (45 DTE, ~0.25Δ)", price: "$2.00" },
    ],
    sample: {
      underlying: "AAPL",
      underlyingPrice: "$192",
      credit: "Net debit: $42.00/share  ($4,200 total vs $19,200 for 100 shares)",
      maxProfit: "$200 this cycle  (short call credit; repeat each 30–45 days)",
      maxLoss: "$4,200  (net debit if LEAPS expires worthless)",
      breakeven: "$197  (LEAPS strike 155 + net debit 42)",
      note: "78% less capital than buying 100 shares. Keep selling calls each cycle to reduce your LEAPS cost basis over time.",
    },
    regimes: {
      DEFENSIVE: { availability: "blocked",   note: "Volatility crushes LEAPS value; bad time to buy premium." },
      NORMAL:    { availability: "limited",   note: "Needs confirmed uptrend (ADX > 25) to work well." },
      GROWTH:    { availability: "available", note: "Bullish regime with strong trend — ideal setup." },
    },
    layers: ["Growth"],
    bands: ["C", "D"],
    tip: "IV Rank < 40 when buying the LEAPS — you are the buyer here, so high IV works against you. Target LEAPS delta 0.70–0.85 so the position moves closely with the stock.",
  },
  {
    slug: "cash-secured-put",
    name: "Cash-Secured Put",
    tagline: "Sell a put, keep the cash ready to buy the stock if assigned.",
    description:
      "Sell a single put and hold enough cash to buy 100 shares at the strike price if assigned. You collect a premium upfront. If the stock stays above the strike at expiry, the put expires worthless and you keep the cash. If assigned, you buy the stock at the strike — effectively entering at a discount equal to the premium received. This is the classic first step of the wheel strategy.",
    structure: "Sell 1× put  +  Hold (strike × 100) in cash as collateral",
    legs: [
      { action: "Sell", contract: "AAPL 180P (45 DTE)", price: "$2.40" },
    ],
    sample: {
      underlying: "AAPL",
      underlyingPrice: "$192",
      credit: "$2.40 / contract  ($240 total)",
      maxProfit: "$240  (put expires worthless above $180)",
      maxLoss: "$17,760  (assigned at $180, stock goes to $0 — minus $240 credit)",
      breakeven: "$177.60  (strike − credit)",
      note: "If assigned at $180 with $2.40 credit, effective cost basis is $177.60. You now own 100 shares and can sell covered calls.",
    },
    regimes: {
      DEFENSIVE: { availability: "limited", note: "Far OTM only; full cash reserve required." },
      NORMAL:    { availability: "available", note: "Core wheel-entry strategy." },
      GROWTH:    { availability: "available", note: "Bullish tilt suits it." },
    },
    layers: ["Base", "Growth"],
    bands: ["A", "B", "C"],
    tip: "Target delta 0.10–0.20 so assignment is unlikely but premium is worthwhile. Have a plan for assignment — either sell covered calls or exit the shares.",
  },
  {
    slug: "put-credit-spread",
    name: "Put Credit Spread",
    tagline: "Collect premium. Keep it if the stock stays up.",
    description:
      "Sell a put at strike A and buy a lower put at strike B on the same expiry. You collect a net credit. If the stock closes above A at expiry, both puts expire worthless and you keep the full credit. Your max loss is the spread width minus the credit.",
    structure: "Sell 1× higher put (A)  +  Buy 1× lower put (B)",
    legs: [
      { action: "Sell", contract: "AAPL 180P (45 DTE)", price: "$2.40" },
      { action: "Buy",  contract: "AAPL 175P (45 DTE)", price: "$1.20" },
    ],
    sample: {
      underlying: "AAPL",
      underlyingPrice: "$192",
      credit: "$1.20 / contract  ($120 total)",
      maxProfit: "$120  (keep the full credit)",
      maxLoss: "$380  (spread $5 − credit $1.20 × 100)",
      breakeven: "$178.80  (short strike − credit)",
      note: "Stock stays above $180 → full profit. Stock falls below $175 → max loss.",
    },
    regimes: {
      DEFENSIVE: { availability: "limited", note: "Far out of the money only." },
      NORMAL:    { availability: "available", note: "Core income strategy." },
      GROWTH:    { availability: "available", note: "Bullish tilt suits it." },
    },
    layers: ["Base", "Growth"],
    bands: ["A", "B", "C"],
    tip: "Target delta 0.10–0.18 (Base) or 0.20–0.30 (Growth). Aim for IV Rank ≥ 30 so the premium is worth the risk.",
  },
  {
    slug: "call-credit-spread",
    name: "Call Credit Spread",
    tagline: "Collect premium. Keep it if the stock stays down.",
    description:
      "Sell a call at strike A and buy a higher call at strike B. You collect a net credit. If the stock closes below A at expiry, both calls expire worthless and you keep the full credit. Used when you expect the stock to stay flat or fall.",
    structure: "Sell 1× lower call (A)  +  Buy 1× higher call (B)",
    legs: [
      { action: "Sell", contract: "NVDA 500C (45 DTE)", price: "$3.50" },
      { action: "Buy",  contract: "NVDA 510C (45 DTE)", price: "$1.80" },
    ],
    sample: {
      underlying: "NVDA",
      underlyingPrice: "$468",
      credit: "$1.70 / contract  ($170 total)",
      maxProfit: "$170  (keep the full credit)",
      maxLoss: "$830  (spread $10 − credit $1.70 × 100)",
      breakeven: "$501.70  (short strike + credit)",
      note: "Stock stays below $500 → full profit. Stock rises above $510 → max loss.",
    },
    regimes: {
      DEFENSIVE: { availability: "available", note: "Bearish tilt suits it." },
      NORMAL:    { availability: "available", note: "Core income strategy." },
      GROWTH:    { availability: "limited", note: "Rising markets work against it." },
    },
    layers: ["Base", "Growth"],
    bands: ["A", "B", "C"],
    tip: "Works well as the bearish leg of an Iron Condor, or standalone when the stock looks extended or approaching resistance.",
  },
  {
    slug: "iron-condor",
    name: "Iron Condor",
    tagline: "Profit when the stock stays inside a range.",
    description:
      "Combine a Put Credit Spread below the stock and a Call Credit Spread above it. You collect two credits. The stock needs to stay between the two short strikes for full profit. Best in calm, range-bound markets with elevated implied volatility.",
    structure: "Buy far put (A)  Sell near put (B)  Sell near call (C)  Buy far call (D)",
    legs: [
      { action: "Buy",  contract: "SPY 440P (45 DTE)", price: "$0.80" },
      { action: "Sell", contract: "SPY 445P (45 DTE)", price: "$1.60" },
      { action: "Sell", contract: "SPY 465C (45 DTE)", price: "$1.50" },
      { action: "Buy",  contract: "SPY 470C (45 DTE)", price: "$0.75" },
    ],
    sample: {
      underlying: "SPY",
      underlyingPrice: "$455",
      credit: "$1.55 / contract  ($155 total, net of all 4 legs)",
      maxProfit: "$155  (stock stays between $445–$465)",
      maxLoss: "$345  (spread $5 − credit $1.55 × 100)",
      breakeven: "$443.45 on the put side, $466.55 on the call side",
      note: "Wide profit zone — stock has ≈ $20 of room to move in either direction.",
    },
    regimes: {
      DEFENSIVE: { availability: "limited", note: "Wide wings only; halved size." },
      NORMAL:    { availability: "available", note: "Core range strategy." },
      GROWTH:    { availability: "limited", note: "Trends can run through the range." },
    },
    layers: ["Base", "Growth"],
    bands: ["A", "B", "C"],
    tip: "Centre the condor around the current price, skew slightly toward the direction the market is not expected to move. Close at 50% of max profit.",
  },
  {
    slug: "butterfly",
    name: "Butterfly",
    tagline: "Bet the stock pins one exact level at expiry.",
    description:
      "Buy one put (or call), sell two at a middle strike, buy one more at the same distance out. The payoff is highest if the stock closes exactly at the middle strike. Low cost but low probability; works best in low-volatility environments.",
    structure: "Buy 1× outer put  Sell 2× middle put  Buy 1× outer put (symmetric)",
    legs: [
      { action: "Buy",  contract: "MSFT 390P (30 DTE)", price: "$1.00" },
      { action: "Sell", contract: "MSFT 400P (30 DTE) ×2", price: "$2.40 each" },
      { action: "Buy",  contract: "MSFT 410P (30 DTE)", price: "$4.20" },
    ],
    sample: {
      underlying: "MSFT",
      underlyingPrice: "$402",
      credit: "— (net debit: $0.80)",
      maxProfit: "$920  (stock pins $400 exactly at expiry)",
      maxLoss: "$80  (the debit paid)",
      breakeven: "$400.80 and $399.20 (narrow band)",
      note: "Very high R:R but low probability. Treat as a small speculative position.",
    },
    regimes: {
      DEFENSIVE: { availability: "blocked", note: "Low odds when volatility is high." },
      NORMAL:    { availability: "limited", note: "Small size; low win rate." },
      GROWTH:    { availability: "blocked", note: "Trending markets rarely pin." },
    },
    layers: ["Growth"],
    bands: ["C", "D"],
    tip: "Only use in a Normal regime with low IV. The app limits this to Growth-layer, Band C/D positions because of the low win rate.",
  },
  {
    slug: "jade-lizard",
    name: "Jade Lizard",
    tagline: "Short put plus a call spread — no upside risk if sized right.",
    description:
      "Sell a naked put and sell a call credit spread above the current price. If the total credit collected exceeds the width of the call spread, there is no upside risk at all. The main risk is the put going deep in the money on a selloff.",
    structure: "Sell 1× put  +  Sell 1× call spread (short call + long call)",
    legs: [
      { action: "Sell", contract: "META 450P (45 DTE)", price: "$3.00" },
      { action: "Sell", contract: "META 490C (45 DTE)", price: "$2.00" },
      { action: "Buy",  contract: "META 495C (45 DTE)", price: "$1.00" },
    ],
    sample: {
      underlying: "META",
      underlyingPrice: "$468",
      credit: "$4.00 / contract  ($400 total)",
      maxProfit: "$400  (stock stays between $450–$490)",
      maxLoss: "Unlimited downside below $450 put (minus credit)",
      breakeven: "$446 on the downside; no upside loss (credit > spread width)",
      note: "Credit $4 > spread width $5? No — slight upside risk here. Adjust to ensure credit ≥ spread width.",
    },
    regimes: {
      DEFENSIVE: { availability: "blocked", note: "Undefined downside risk." },
      NORMAL:    { availability: "limited", note: "Needs high implied volatility." },
      GROWTH:    { availability: "available", note: "Bullish with premium to sell." },
    },
    layers: ["Growth"],
    bands: ["C", "D"],
    tip: "Verify that total credit received ≥ call spread width before entering. Otherwise you have upside risk too.",
  },
  {
    slug: "straddle-strangle",
    name: "Straddle / Strangle",
    tagline: "Large premium collected; large risk if the stock moves.",
    description:
      "Sell a call and a put at the same (straddle) or different (strangle) strikes. You collect two premiums. Profit if the stock stays near the strikes at expiry. The risk is undefined: a large move in either direction can exceed the credit collected.",
    structure: "Sell 1× ATM call  +  Sell 1× ATM put  (straddle)  — or at different strikes (strangle)",
    legs: [
      { action: "Sell", contract: "AMZN 190C (30 DTE) [ATM]", price: "$4.50" },
      { action: "Sell", contract: "AMZN 190P (30 DTE) [ATM]", price: "$4.20" },
    ],
    sample: {
      underlying: "AMZN",
      underlyingPrice: "$190",
      credit: "$8.70 / contract  ($870 total)",
      maxProfit: "$870  (stock closes exactly at $190)",
      maxLoss: "Undefined — losses grow as the stock moves away",
      breakeven: "$181.30 on the downside, $198.70 on the upside",
      note: "High premium but high risk. Only for Growth-layer, Band D (smallest allocation bucket).",
    },
    regimes: {
      DEFENSIVE: { availability: "blocked", note: "Undefined risk in a falling regime." },
      NORMAL:    { availability: "limited", note: "Undefined risk; small size only." },
      GROWTH:    { availability: "limited", note: "Watch for breakouts." },
    },
    layers: ["Growth"],
    bands: ["D"],
    tip: "Use only when IV Rank is very high (≥ 50). Close early at 25–50% profit. Have a stop-loss plan before entering.",
  },
];

const AVAIL_LABEL: Record<Availability, string> = {
  available: "Available",
  limited: "Limited",
  blocked: "Blocked",
};
const AVAIL_TONE: Record<Availability, string> = {
  available: "bg-green-100 text-green-800",
  limited: "bg-amber-100 text-amber-800",
  blocked: "bg-red-100 text-red-800",
};
const REGIME_LABEL: Record<string, string> = {
  DEFENSIVE: "Defensive",
  NORMAL: "Normal",
  GROWTH: "Growth",
};

function AvailBadge({ a }: { a: Availability }) {
  return (
    <span className={classNames("inline-block rounded-full px-2 py-0.5 text-xs font-medium", AVAIL_TONE[a])}>
      {AVAIL_LABEL[a]}
    </span>
  );
}

/** Made-up numbers that show how the strategy works, marked so they are not read as prices. */
function SampleTrade({ s, reason }: { s: StrategyDef; reason?: string }) {
  return (
    <>
      <p role="note" className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
        <span className="font-semibold">Sample Data, Not Live Prices.</span> {reason}
      </p>
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
            Sample Trade — {s.sample.underlying} @ {s.sample.underlyingPrice}
          </p>
          <div className="rounded-md border border-slate-200 overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-[10px] text-slate-500 uppercase tracking-wider">
                <tr>
                  <th className="px-3 py-2 text-left font-semibold">Action</th>
                  <th className="px-3 py-2 text-left font-semibold">Contract</th>
                  <th className="px-3 py-2 text-right font-semibold">Price</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {s.legs.map((leg) => (
                  <tr key={`${leg.action}-${leg.contract}`} className={leg.action === "Sell" ? "bg-white" : "bg-slate-50/60"}>
                    <td className={classNames("px-3 py-2 font-semibold text-xs", leg.action === "Sell" ? "text-green-700" : "text-slate-400")}>
                      {leg.action}
                    </td>
                    <td className="px-3 py-2 font-mono text-xs text-slate-700">{leg.contract}</td>
                    <td className="px-3 py-2 text-right font-mono text-xs text-slate-700">{leg.price}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* key numbers */}
        <div className="grid grid-cols-2 gap-3">
          {s.sample.credit && (
            <div className="rounded-md border border-green-100 bg-green-50 px-3 py-2.5">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-green-600 mb-0.5">Credit received</p>
              <p className="text-sm font-semibold text-green-800">{s.sample.credit}</p>
            </div>
          )}
          <div className="rounded-md border border-green-100 bg-green-50 px-3 py-2.5">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-green-600 mb-0.5">Max profit</p>
            <p className="text-sm font-semibold text-green-800">{s.sample.maxProfit}</p>
          </div>
          <div className="rounded-md border border-red-100 bg-red-50 px-3 py-2.5">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-red-600 mb-0.5">Max loss</p>
            <p className="text-sm font-semibold text-red-800">{s.sample.maxLoss}</p>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2.5">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-0.5">Breakeven</p>
            <p className="text-sm font-semibold text-slate-700">{s.sample.breakeven}</p>
          </div>
        </div>

        {s.sample.note && (
          <p className="text-xs text-slate-500 italic leading-relaxed">{s.sample.note}</p>
        )}
    </>
  );
}

function StrategyDetail({ s, compact = false, trade }: { s: StrategyDef; compact?: boolean; trade?: ReactNode }) {
  return (
    <div className="space-y-4">
      {/* debit strategy banner */}
      {s.isDebit && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 font-medium">
          ⚠ Debit strategy — you <em>buy</em> premium here, not sell it. IV Rank should be low (&lt; 40) at entry.
        </div>
      )}

      {/* full-width description row */}
      <p className="text-sm text-slate-700 leading-relaxed">{s.description}</p>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 lg:gap-8">
      {/* ── LEFT: what it is ── */}
      <div className="space-y-4">
        {/* structure */}
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Structure</p>
          <div className="rounded-md bg-slate-50 border border-slate-200 px-3 py-2.5 font-mono text-xs text-slate-700 leading-relaxed">
            {s.structure}
          </div>
        </div>

        {/* regime suitability */}
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1.5">Regime Suitability</p>
          <div className="grid grid-cols-3 gap-2">
            {(["DEFENSIVE", "NORMAL", "GROWTH"] as const).map((r) => (
              <div key={r} className="rounded-md border border-slate-200 bg-white px-2.5 py-2">
                <p className="text-[10px] font-semibold text-slate-500 mb-1">{REGIME_LABEL[r]}</p>
                <AvailBadge a={s.regimes[r].availability} />
                <p className="mt-1 text-[11px] text-slate-500 leading-snug">{s.regimes[r].note}</p>
              </div>
            ))}
          </div>
        </div>

        {/* layers + bands */}
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Layers</p>
            <div className="flex gap-1">
              {s.layers.map((l) => (
                <span key={l} className="inline-block rounded bg-blue-50 px-1.5 py-0.5 text-xs font-medium text-blue-700">
                  {l}
                </span>
              ))}
            </div>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1">Capital Bands</p>
            <div className="flex gap-1">
              {s.bands.map((b) => (
                <span key={b} className="inline-block rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
                  {b}
                </span>
              ))}
            </div>
          </div>
        </div>

      </div>

      {/* ── RIGHT: the trade ── */}
      <div className="space-y-4">{trade ?? <SampleTrade s={s} />}</div>
    </div>

    {/* full-width tip + action buttons row */}
    <div className="flex flex-col sm:flex-row sm:items-center gap-3">
      <div className="flex-1 rounded-md border border-indigo-100 bg-indigo-50 px-3 py-2.5 text-xs text-indigo-900 leading-relaxed">
        <span className="font-semibold">Tip: </span>{s.tip}
      </div>
      <div className="flex flex-shrink-0 gap-2">
        <Link
          to={`/screener?strategy=${encodeURIComponent(s.name)}`}
          className="inline-flex items-center gap-1.5 rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
        >
          Screener <ExternalLink className="w-3 h-3" />
        </Link>
        <Link
          to="/analyze"
          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          Analyze ticker <ExternalLink className="w-3 h-3" />
        </Link>
        {!compact && (
          <Link
            to="/strategy-matrix"
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Strategy Matrix <ExternalLink className="w-3 h-3" />
          </Link>
        )}
      </div>
    </div>
    </div>
  );
}

export function StrategyDetailPage() {
  const { strategy: slug } = useParams<{ strategy: string }>();
  const s = STRATEGIES.find((x) => x.slug === slug);
  const [search] = useSearchParams();
  const pickId = search.get("pick");
  const list = search.get("list") === "daily" ? "daily" : "weekly";

  if (!s) {
    return (
      <div className="space-y-4">
        <Link to="/strategies" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700">
          <ArrowLeft className="w-4 h-4" /> Back to Strategy Guide
        </Link>
        <p className="text-sm text-red-600">Strategy not found.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Link to="/strategies" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700">
        <ArrowLeft className="w-4 h-4" /> Back to Strategy Guide
      </Link>
      <PageHeader title={s.name} subtitle={s.tagline} />
      <StrategyTickerHeader pickId={pickId} symbol={search.get("symbol")} list={list} />
      {pickId && <PickTradeCard key={`${s.slug}-${pickId}`} slug={s.slug} pickId={pickId} list={list} />}
      <Card>
        <StrategyDetail
          s={s}
          trade={
            <StrategyLiveTrade
              key={s.slug}
              slug={s.slug}
              pickId={pickId}
              list={list}
              symbol={search.get("symbol")}
              sample={(reason) => <SampleTrade s={s} reason={reason} />}
            />
          }
        />
      </Card>
    </div>
  );
}

const REGIME_FILTER_OPTIONS: { value: RegimeState | "ALL"; label: string }[] = [
  { value: "ALL", label: "All strategies" },
  { value: "DEFENSIVE", label: "Defensive" },
  { value: "NORMAL", label: "Normal" },
  { value: "GROWTH", label: "Growth" },
];

const GATE_TONE: Record<string, string> = {
  clear: "bg-green-100 text-green-800 border-green-200",
  blocked: "bg-red-100 text-red-800 border-red-200",
};
const REGIME_TONE: Record<string, string> = {
  DEFENSIVE: "bg-amber-100 text-amber-800 border-amber-200",
  NORMAL: "bg-blue-100 text-blue-800 border-blue-200",
  GROWTH: "bg-green-100 text-green-800 border-green-200",
  UNKNOWN: "bg-slate-100 text-slate-600 border-slate-200",
};

export function StrategyGuidePage() {
  const gate = useMasterGate();
  const [regimeFilter, setRegimeFilter] = useState<RegimeState | "ALL">("ALL");

  const currentRegime = gate.data?.regime.state ?? null;
  const gateStatus = gate.data?.clear;
  const regimeScore = gate.data?.regime.score;

  const filtered = regimeFilter === "ALL"
    ? STRATEGIES
    : STRATEGIES.filter((s) => s.regimes[regimeFilter as keyof typeof s.regimes].availability !== "blocked");

  const counts = regimeFilter !== "ALL" && currentRegime
    ? {
        available: filtered.filter((s) => s.regimes[regimeFilter as keyof typeof s.regimes].availability === "available").length,
        limited: filtered.filter((s) => s.regimes[regimeFilter as keyof typeof s.regimes].availability === "limited").length,
      }
    : null;

  return (
    <div className="space-y-5">
      {/* ── header area ── */}
      <div className="rounded-lg border border-slate-200 bg-white px-5 py-4">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          {/* title + subtitle */}
          <div className="flex flex-wrap items-baseline gap-x-3">
            <h1 className="text-xl font-bold text-slate-900">Strategy Guide</h1>
            <p className="text-sm text-slate-500">
              How each strategy works, when the app recommends it, and a worked example with real numbers.
            </p>
            <p className="mt-1 w-full text-xs text-slate-400 italic">
              Sample numbers are illustrative — always check the gate and use the Screener for live contracts.
            </p>
          </div>

          {/* live regime + gate badges */}
          <div className="flex flex-col items-start sm:items-end gap-2 flex-shrink-0">
            {gate.isLoading ? (
              <span className="text-xs text-slate-400">Loading regime…</span>
            ) : gate.isError || !gate.data ? (
              <span className="text-xs text-slate-400">Regime unavailable</span>
            ) : (
              <>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500">Current regime</span>
                  <span className={classNames(
                    "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                    REGIME_TONE[currentRegime ?? "UNKNOWN"],
                  )}>
                    {currentRegime ?? "Unknown"}
                    {regimeScore !== null && regimeScore !== undefined && (
                      <span className="font-normal opacity-70">· {regimeScore}</span>
                    )}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-500">Trade gate</span>
                  <span className={classNames(
                    "inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold",
                    gateStatus === true ? GATE_TONE.clear : GATE_TONE.blocked,
                  )}>
                    {gateStatus === true ? "Clear" : gateStatus === false ? "Blocked" : "Unknown"}
                  </span>
                </div>
              </>
            )}
          </div>
        </div>

        {/* filter chips */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {REGIME_FILTER_OPTIONS.map(({ value, label }) => {
            const isActive = regimeFilter === value;
            const isCurrent = value !== "ALL" && value === currentRegime;
            return (
              <button
                key={value}
                type="button"
                onClick={() => setRegimeFilter(value)}
                className={classNames(
                  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                  isActive
                    ? "bg-indigo-600 border-indigo-600 text-white"
                    : "bg-white border-slate-300 text-slate-600 hover:border-slate-400 hover:text-slate-800",
                )}
              >
                {label}
                {isCurrent && (
                  <span className={classNames(
                    "rounded-full px-1 py-0.5 text-[9px] font-bold leading-none",
                    isActive ? "bg-white/20 text-white" : "bg-indigo-100 text-indigo-700",
                  )}>
                    now
                  </span>
                )}
              </button>
            );
          })}

          {/* summary line */}
          {counts ? (
            <span className="ml-1 text-xs text-slate-500">
              {counts.available} available · {counts.limited} limited in {REGIME_LABEL[regimeFilter]}
            </span>
          ) : (
            <span className="ml-1 text-xs text-slate-400">{STRATEGIES.length} strategies</span>
          )}
        </div>
      </div>

      {/* ── strategy cards ── */}
      <div className="space-y-5">
        {filtered.map((s) => (
          <Card
            key={s.slug}
            title={
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="font-semibold text-slate-900">{s.name}</span>
                  <span className="ml-2 text-sm font-normal text-slate-500">{s.tagline}</span>
                </div>
                <div className="flex gap-1.5 flex-shrink-0">
                  {(["DEFENSIVE", "NORMAL", "GROWTH"] as const).map((r) => (
                    <span
                      key={r}
                      className={classNames(
                        "inline-block rounded-full px-2 py-0.5 text-[10px] font-medium whitespace-nowrap",
                        r === currentRegime ? "ring-1 ring-inset ring-current/40" : "",
                        AVAIL_TONE[s.regimes[r].availability],
                      )}
                    >
                      {REGIME_LABEL[r][0]}: {AVAIL_LABEL[s.regimes[r].availability]}
                    </span>
                  ))}
                </div>
              </div>
            }
            actions={
              <Link
                to={`/strategies/${s.slug}`}
                className="text-xs text-indigo-600 hover:underline whitespace-nowrap"
              >
                Full detail →
              </Link>
            }
          >
            <StrategyDetail s={s} compact />
          </Card>
        ))}
      </div>
    </div>
  );
}
