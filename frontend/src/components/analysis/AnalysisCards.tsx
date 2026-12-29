import type { ReactNode } from "react";

import { TITLES } from "../../constants/titles";
import type { DataStatus, TickerAnalysis } from "../../types";
import { classNames, fmtDay, fmtUsd } from "../../utils";

const DASH = "—";
const num = (v: number | null, digits = 2) => (v === null ? DASH : v.toFixed(digits));
function ColoredPct({ v }: { v: number | null }) {
  if (v === null) return <span>{DASH}</span>;
  const cls = v >= 0 ? "text-green-700" : "text-red-600";
  return <span className={cls}>{v >= 0 ? "+" : ""}{v.toFixed(1)}%</span>;
}

function MiniBar({ value, min = 0, max = 100, lowEnd = 30, highEnd = 70 }: {
  value: number; min?: number; max?: number; lowEnd?: number; highEnd?: number;
}) {
  const clamp = Math.min(max, Math.max(min, value));
  const pct = ((clamp - min) / (max - min)) * 100;
  const markerColor = value <= lowEnd ? "bg-green-500" : value >= highEnd ? "bg-red-500" : "bg-amber-400";
  return (
    <div className="relative h-1.5 w-20 rounded-full bg-gray-200 flex-shrink-0">
      <div
        className={`absolute top-0 h-1.5 w-1.5 -translate-x-1/2 rounded-full ${markerColor}`}
        style={{ left: `${pct}%` }}
      />
    </div>
  );
}
function Section({ title, data, children }: { title: ReactNode; data?: DataStatus; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm tabular-nums shadow-sm">
      <h2 className="mb-2 text-base font-semibold">{title}</h2>
      {data?.status === "unavailable" ? (
        <p className="text-slate-600">Unavailable right now.</p>
      ) : (
        <>
          {children}
          {data?.status === "partial" && (
            <p className="mt-2 text-xs text-slate-500">Some values are unavailable.</p>
          )}
        </>
      )}
    </section>
  );
}

export function GateCard({ a }: { a: TickerAnalysis }) {
  const { gate, regime, technicals } = a;
  const blocked = gate.rules.filter((r) => r.status === "blocked");
  const unverified = gate.rules.filter((r) => r.status === "not_evaluated" && r.message);
  const downtrend = blocked.some((r) => r.rule_id === "BR-010");
  // Soft RSI warning for short-put strategies: overbought increases reversal risk
  const rsiOverbought =
    technicals.rsi_14 !== null &&
    technicals.rsi_14 > 70 &&
    gate.entry_status !== "paused" &&
    a.recommendations.some((r) => /put/i.test(r.strategy));

  let title = "Market and ticker rules pass";
  let tone = "border-green-300 bg-green-50 text-green-900";
  if (gate.entry_status === "paused") {
    title = downtrend
      ? "New trades are paused: the market is in a downtrend"
      : `New trades in ${a.symbol} are paused`;
    tone = "border-red-300 bg-red-50 text-red-900";
  } else if (blocked.length) {
    title = "Gate enforcement is off: the rules below are failing";
    tone = "border-red-300 bg-red-50 text-red-900";
  } else if (gate.entry_status === "review_only") {
    title = "The gate could not be fully verified";
    tone = "border-gray-300 bg-gray-100 text-gray-800";
  }

  return (
    <div role="status" className={classNames("rounded-lg border px-4 py-3 text-sm", tone)}>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1 min-w-0">
          <p className="text-base font-bold">{title}</p>
          {downtrend && regime.spy_price !== null && regime.spy_ma200 !== null && (
            <p>
              SPY is at {regime.spy_price.toFixed(2)},{" "}
              {Math.abs((regime.spy_price / regime.spy_ma200 - 1) * 100).toFixed(1)}% below its 200-day
              average of {regime.spy_ma200.toFixed(2)}.
            </p>
          )}
          {blocked.length > 0 && (
            <ul className="list-disc pl-5">
              {blocked
                .filter((r) => !(downtrend && r.rule_id === "BR-010"))
                .map((r) => (
                  <li key={r.rule_id}>{r.message}</li>
                ))}
            </ul>
          )}
          {rsiOverbought && (
            <p className="mt-1 rounded bg-amber-50 border border-amber-200 px-2 py-1 text-amber-800 text-xs">
              RSI {technicals.rsi_14!.toFixed(1)} — overbought. Short-put setups carry higher
              reversal risk near resistance.
            </p>
          )}
        </div>
        <div className="flex-shrink-0 text-right space-y-1">
          <p className="text-xs opacity-75">
            {gate.entry_status === "contract_check_required"
              ? "No contract cleared yet."
              : "Review only."}
          </p>
          <details className="text-left">
            <summary className="cursor-pointer text-xs underline text-right list-none">Rule details</summary>
            <ul className="mt-1 space-y-0.5 text-xs max-w-xs">
              {[...blocked, ...unverified].map((r) => (
                <li key={r.rule_id}>
                  <span className="font-mono">{r.rule_id}</span>: {r.message}
                </li>
              ))}
              <li>
                Passed:{" "}
                {gate.rules
                  .filter((r) => r.status === "clear")
                  .map((r) => r.rule_id)
                  .join(", ") || "none"}
              </li>
            </ul>
          </details>
        </div>
      </div>
    </div>
  );
}

export function TechnicalsCard({ a }: { a: TickerAnalysis }) {
  const t = a.technicals;
  const m = t.moving_averages;
  const price = a.quote.price;

  const trendColor =
    t.trend === "bullish" ? "text-green-700" :
    t.trend === "bearish" ? "text-red-600" : "text-amber-600";

  const maAvg = (v: number | null) => {
    if (v === null || price === null) return <span>{num(v)}</span>;
    const above = price > v;
    return (
      <span className={above ? "text-green-700" : "text-red-600"}>
        {v.toFixed(2)}
        <span className="ml-1 text-xs">{above ? "▲" : "▼"}</span>
      </span>
    );
  };

  const rsi = t.rsi_14;
  const rsiColor = rsi === null ? "" : rsi <= 30 ? "text-green-700" : rsi >= 70 ? "text-red-600" : "text-slate-700";
  const rsiLabel = rsi === null ? "" : rsi <= 30 ? " oversold" : rsi >= 70 ? " overbought" : "";

  const boll = t.bollinger_position;
  const bollLabel = boll === null ? DASH : `${num(boll)} ${boll <= 0.2 ? "— near lower" : boll >= 0.8 ? "— near upper" : "— mid"}`;

  const trendWord = t.trend.charAt(0).toUpperCase() + t.trend.slice(1);
  const title = t.trend === "unavailable" ? "Technicals" : (
    <span>Technicals: <span className={trendColor}>{trendWord} Trend</span></span>
  );

  return (
    <Section title={title} data={t.data}>
      {/* Support / resistance */}
      <div className="mb-3">
        <p className="mb-1 text-xs font-medium text-slate-500 uppercase tracking-wide">Levels</p>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <p className="mb-1 text-xs text-slate-500">Support</p>
            <div className="flex flex-wrap gap-1">
              {t.support.length ? t.support.map((s) => (
                <span key={s} className="rounded bg-green-100 px-1.5 py-0.5 text-xs text-green-800">${s.toFixed(2)}</span>
              )) : <span className="text-slate-400 text-xs">None found</span>}
            </div>
          </div>
          <div>
            <p className="mb-1 text-xs text-slate-500">Resistance</p>
            <div className="flex flex-wrap gap-1">
              {t.resistance.length ? t.resistance.map((r) => (
                <span key={r} className="rounded bg-red-100 px-1.5 py-0.5 text-xs text-red-800">${r.toFixed(2)}</span>
              )) : <span className="text-slate-400 text-xs">None found</span>}
            </div>
          </div>
        </div>
      </div>

      {/* Moving averages */}
      <div className="mb-3">
        <p className="mb-1 text-xs font-medium text-slate-500 uppercase tracking-wide">Moving averages vs price</p>
        <div className="grid grid-cols-2 gap-x-6 gap-y-0.5">
          {[["SMA 20", m.sma_20], ["SMA 50", m.sma_50], ["SMA 200", m.sma_200],
            ["EMA 20", m.ema_20], ["EMA 50", m.ema_50], ["EMA 200", m.ema_200]].map(([label, v]) => (
            <div key={label as string} className="flex justify-between py-0.5 border-b border-slate-100">
              <span className="text-slate-900">{label as string}</span>
              {maAvg(v as number | null)}
            </div>
          ))}
        </div>
      </div>

      <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
      {/* Momentum */}
      <div>
        <p className="mb-1 text-xs font-medium text-slate-500 uppercase tracking-wide">Momentum</p>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-x-3">
            <span className="text-slate-900">RSI 14</span>
            <div className="ml-auto flex items-center gap-2">
              {rsi !== null && <MiniBar value={rsi} lowEnd={30} highEnd={70} />}
              <span className={classNames("text-right", rsiColor)}>
                {num(rsi, 1)}{rsiLabel}
              </span>
            </div>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-900">MACD / signal</span>
            {t.macd ? (
              <span className={t.macd.line >= 0 ? "text-green-700" : "text-red-600"}>
                {num(t.macd.line)} / {num(t.macd.signal)}
              </span>
            ) : <span>{DASH}</span>}
          </div>
          <div className="flex justify-between">
            <span className="text-slate-900">ADX 14</span>
            <span className={t.adx_14 !== null && t.adx_14 >= 25 ? "text-amber-700 font-medium" : ""}>
              {num(t.adx_14, 1)}{t.adx_14 !== null && t.adx_14 >= 25 ? " (strong)" : ""}
            </span>
          </div>
        </div>
      </div>

      {/* Volatility & bands */}
      <div>
        <p className="mb-1 text-xs font-medium text-slate-500 uppercase tracking-wide">Volatility &amp; bands</p>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-x-3">
            <span className="text-slate-900">Bollinger position</span>
            <div className="ml-auto flex items-center gap-2">
              {boll !== null && <MiniBar value={Math.min(1, Math.max(0, boll))} min={0} max={1} lowEnd={0.2} highEnd={0.8} />}
              <span className="text-right">{bollLabel}</span>
            </div>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-900">ATR 14</span>
            <span>{t.atr_14 === null ? DASH : `${num(t.atr_14)} (${num(t.atr_percent, 1)}%)`}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-900">30-day vol</span>
            <span>{t.realized_vol_30d === null ? DASH : `${(t.realized_vol_30d * 100).toFixed(1)}%`}</span>
          </div>
        </div>
      </div>

      </div>
    </Section>
  );
}

export function RelativeStrengthCard({ a }: { a: TickerAnalysis }) {
  const { periods, data } = a.relative_strength;
  const etf = periods[0]?.sector_etf ?? null;
  return (
    <Section title={TITLES.ANALYSIS.RELATIVE_STRENGTH} data={data}>
      <table className="w-full text-right">
        <thead>
          <tr className="border-b border-slate-200">
            <th scope="col" className="py-1 text-left">Period</th>
            <th scope="col">{a.symbol}</th>
            <th scope="col">SPY</th>
            <th scope="col">QQQ</th>
            {etf && <th scope="col">{etf}</th>}
          </tr>
        </thead>
        <tbody>
          {periods.map((p) => (
            <tr key={p.period} className="border-b border-slate-100 last:border-0">
              <th scope="row" className="py-1 text-left">{p.period}</th>
              <td><ColoredPct v={p.ticker_return_pct} /></td>
              <td><ColoredPct v={p.spy_return_pct} /></td>
              <td><ColoredPct v={p.qqq_return_pct} /></td>
              {etf && <td><ColoredPct v={p.sector_return_pct} /></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

export function DatesCard({ a }: { a: TickerAnalysis }) {
  return (
    <Section title={TITLES.ANALYSIS.UPCOMING_DATES} data={a.catalysts_data.status === "unavailable" ? a.catalysts_data : undefined}>
      {a.catalysts.length === 0 && <p>No earnings or dividend dates found.</p>}
      <ul>
        {a.catalysts.map((c) => (
          <li key={c.kind}>
            {c.label}: {fmtDay(c.event_date)}
          </li>
        ))}
      </ul>
      {a.catalysts_data.missing_fields.includes("earnings") && (
        <p>The next earnings date is unknown.</p>
      )}
      <p className="mt-1 text-xs text-slate-500">Macro events are not covered.</p>
    </Section>
  );
}

export function PortfolioCard({ a }: { a: TickerAnalysis }) {
  const { existing_exposure: held, relationships, threshold } = a.portfolio_correlation;
  return (
    <Section title={TITLES.ANALYSIS.YOUR_PORTFOLIO}>
      {held.open_trades === 0 ? (
        <p>You hold no open trade in {a.symbol}.</p>
      ) : (
        <p>
          <strong>You already hold {a.symbol}:</strong> {held.open_trades} open trade
          {held.open_trades === 1 ? "" : "s"}
          {held.capital_at_risk !== null && `, ${fmtUsd(held.capital_at_risk)} at risk`}
          {held.equity_pct !== null && ` (${held.equity_pct.toFixed(1)}% of equity)`}
          {held.bands.length > 0 && `, band ${held.bands.join(", ")}`}.
        </p>
      )}
      {relationships.length === 0 ? (
        <p className="mt-2 text-slate-600">No other holdings to compare.</p>
      ) : (
        <table className="mt-2 w-full text-right">
          <thead>
            <tr className="border-b border-slate-200">
              <th scope="col" className="py-1 text-left">Holding</th>
              <th scope="col">Correlation</th>
              <th scope="col">Limit {threshold}</th>
            </tr>
          </thead>
          <tbody>
            {relationships.map((r) => (
              <tr key={r.held_symbol} className="border-b border-slate-100 last:border-0">
                <th scope="row" className="py-1 text-left">{r.held_symbol}</th>
                <td>{num(r.correlation)}</td>
                <td className={r.status === "blocked" ? "font-semibold text-red-800" : undefined}>
                  {r.status === "blocked" ? "Blocked" : r.status === "clear" ? "Clear" : "Unavailable"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Section>
  );
}

export function StrategyCard({ a }: { a: TickerAnalysis }) {
  const ideas = a.recommendations;
  const { current_iv: iv, iv_reference_dte: dte } = a.volatility;
  const setup = ideas[0]?.setup;
  const paused = a.gate.entry_status === "paused";
  const { iv_rank: rank, iv_history_days: days, iv_history_needed: needed } = a.volatility;
  const rankText =
    rank === null
      ? `IV Rank not verified: ${days} of ${needed} days of history.`
      : `IV Rank ${rank.toFixed(0)}, which ${setup?.iv_rank_check === "met" ? "meets" : "does not meet"} the minimum.`;
  return (
    <Section title={TITLES.ANALYSIS.STRATEGY_IDEAS}>
      <p className="text-slate-600">
        {paused
          ? "New trades are paused, so these are for review only and scores are hidden."
          : "The match score compares conditions. It is not a win probability."}
      </p>
      {a.recommendations_reason && <p className="mt-2">{a.recommendations_reason}</p>}
      {a.recommendations_context.length > 0 && (
        <ul className="mt-2 list-disc pl-4 space-y-0.5">
          {a.recommendations_context.map((line) => (
            <li key={line} className="text-xs text-slate-600">{line}</li>
          ))}
        </ul>
      )}
      <ol className="mt-2 grid gap-2 grid-cols-[repeat(auto-fit,minmax(min(16rem,100%),1fr))]">
        {ideas.map((idea) => (
          <li key={idea.strategy} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 list-none">
            <div className="flex items-start justify-between gap-1 mb-1">
              <p className="font-semibold leading-snug">
                {idea.rank}. {idea.strategy}
              </p>
              {!paused && (
                <span className="flex-shrink-0 rounded bg-indigo-100 px-1.5 py-0.5 text-xs font-medium text-indigo-800">
                  {Math.round(idea.match_score)}/100
                </span>
              )}
            </div>
            {(idea.availability === "limited" || idea.score_coverage < 100) && (
              <p className="text-xs text-slate-400 mb-1">
                {idea.availability === "limited" && "Limited in this regime. "}
                {idea.score_coverage < 100 && `${idea.score_coverage}% factors scored.`}
              </p>
            )}
            <ul className="list-disc pl-4 space-y-0.5">
              {idea.rationale.map((line) => {
                const regime = idea.availability === "limited" ? "text-amber-600" : "text-green-700";
                const cls = line.startsWith("Regime:")
                  ? regime
                  : /poor fit/i.test(line) ? "text-red-600" : /partial fit/i.test(line) ? "text-amber-600" : /good fit/i.test(line) ? "text-green-700" : "text-slate-600";
                return <li key={line} className={`text-xs ${cls}`}>{line}</li>;
              })}
            </ul>
          </li>
        ))}
      </ol>
      {setup && (
        <p className="mt-2">
          Usual setup for the {setup.layer === "base" ? "Base" : "Growth"} layer:{" "}
          {setup.target_dte_min}–{setup.target_dte_max} days, short delta{" "}
          {setup.target_delta_min.toFixed(2)}–{setup.target_delta_max.toFixed(2)}, IV Rank above{" "}
          {setup.iv_rank_minimum}.
        </p>
      )}
      <p className="mt-1 text-xs text-slate-500">
        {iv === null
          ? "Implied volatility is unavailable. Outside market hours the option quotes are often empty."
          : `Implied volatility ${(iv * 100).toFixed(1)}% at the money, ${dte} days out.`}{" "}
        {rankText} No contract is selected.
      </p>
    </Section>
  );
}

const REGIME_TONE: Record<string, string> = {
  DEFENSIVE: "bg-amber-100 text-amber-800",
  NORMAL: "bg-blue-100 text-blue-800",
  GROWTH: "bg-green-100 text-green-800",
};

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  );
}

/** Market regime as a one-row strip that sits beside the ticker. */
export function RegimeCard({ a }: { a: TickerAnalysis }) {
  const r = a.regime;
  const spyGapPct =
    r.spy_price !== null && r.spy_ma200 !== null
      ? (r.spy_price / r.spy_ma200 - 1) * 100
      : null;
  return (
    <section className="text-sm tabular-nums">
      <h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
        {TITLES.ANALYSIS.MARKET_REGIME}
      </h2>
      {r.data.status === "unavailable" ? (
        <p className="text-slate-600">Unavailable right now.</p>
      ) : (
        <>
          <dl className="flex flex-wrap gap-x-6 gap-y-2">
            <Stat label="State">
              <span className={classNames("rounded-full px-2 py-0.5 text-xs font-semibold", REGIME_TONE[r.state] ?? "bg-slate-100 text-slate-700")}>
                {r.state}
              </span>
              {r.score !== null && <span className="ml-1">score {r.score}</span>}
            </Stat>
            <Stat label="VIX">{num(r.vix, 1)}</Stat>
            {spyGapPct !== null && (
              <Stat label={`SPY vs 200-day MA (${r.spy_ma200!.toFixed(2)})`}>
                {r.spy_price!.toFixed(2)}{" "}
                <span className={spyGapPct >= 0 ? "text-green-700" : "text-red-600"}>
                  {spyGapPct >= 0 ? "+" : ""}
                  {spyGapPct.toFixed(1)}%
                </span>
              </Stat>
            )}
            {r.layer_split && (
              <Stat label="Base/Growth split">
                {r.layer_split.base}/{r.layer_split.growth}
              </Stat>
            )}
            <Stat label="Layer for this ticker">{a.layer === "base" ? "Base" : "Growth"}</Stat>
          </dl>
          {r.data.status === "partial" && (
            <p className="mt-1 text-xs text-slate-500">Some values are unavailable.</p>
          )}
        </>
      )}
    </section>
  );
}

const VALUATION_LABELS = {
  undervalued: { text: "Undervalued", tone: "bg-green-100 text-green-800" },
  fairly_valued: { text: "Fairly valued", tone: "bg-blue-100 text-blue-800" },
  overvalued: { text: "Overvalued", tone: "bg-red-100 text-red-800" },
  not_available: { text: "No fair value", tone: "bg-slate-100 text-slate-500" },
} as const;

/** Colour of a bank's price-to-book number, matching the badge. */
const PB_COLORS = {
  undervalued: "text-green-700",
  fairly_valued: "text-blue-700",
  overvalued: "text-red-600",
  not_available: "",
} as const;

export function ValuationCard({ a }: { a: TickerAnalysis }) {
  const v = a.valuation;
  if (!v) return null;
  const label = VALUATION_LABELS[v.status];
  const byBook = v.method === "price_to_book";
  const rows: [string, string, string?][] = [
    ["P/E", num(v.pe)],
    [`Sector P/E${v.sector_etf ? ` (${v.sector_etf})` : ""}`, num(v.sector_pe)],
    ["PEG", num(v.peg)],
    ["P/B", num(v.pb), byBook ? PB_COLORS[v.status] : undefined],
    ["P/S", num(v.ps)],
    ["EPS (12 months)", v.eps_ttm === null ? DASH : fmtUsd(v.eps_ttm)],
    ["Return on equity", v.roe_pct === null ? DASH : `${v.roe_pct.toFixed(1)}%`],
  ];
  const loss = v.eps_ttm !== null && v.eps_ttm <= 0;
  return (
    <Section
      title={
        <span className="flex flex-wrap items-center gap-2">
          {TITLES.ANALYSIS.VALUATION}
          <span className={classNames("rounded px-1.5 py-0.5 text-xs font-medium", label.tone)}>{label.text}</span>
        </span>
      }
      data={v.data}
    >
      {loss && <p className="text-slate-600">The company lost money over the last 12 months.</p>}
      {/* Our measure beside the analysts', so a disagreement is seen at once. */}
      <dl className="mt-2 grid grid-cols-2 gap-2">
        <div className="flex flex-wrap items-baseline gap-x-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
          <dt className="text-xs text-slate-500">{byBook ? "Price to book" : "Fair value"}</dt>
          <dd className={classNames("font-semibold", byBook && PB_COLORS[v.status])}>
            {byBook ? num(v.pb) : v.intrinsic_value === null ? DASH : fmtUsd(v.intrinsic_value)}
          </dd>
          {!byBook && v.gap_pct !== null && <dd className="font-bold"><ColoredPct v={v.gap_pct} /></dd>}
          <dd className="w-full text-xs text-slate-500">
            {byBook ? "Cheap under 1, expensive over 2" : "Formula estimate, compared with the price"}
          </dd>
        </div>
        <div className="flex flex-wrap items-baseline gap-x-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
          <dt className="text-xs text-slate-500">Analyst target</dt>
          <dd className="font-semibold">{v.analyst_target === null ? DASH : fmtUsd(v.analyst_target)}</dd>
          {v.analyst_target_gap_pct !== null && <dd className="font-bold"><ColoredPct v={v.analyst_target_gap_pct} /></dd>}
          <dd className="w-full text-xs text-slate-500">
            {v.analyst_count !== null ? `${v.analyst_count} analysts · ` : ""}12-month target
          </dd>
        </div>
      </dl>
      {(v.is_relatively_cheap || v.is_relatively_expensive) && (
        <p className={classNames("mt-1 text-xs font-medium", v.is_relatively_cheap ? "text-green-700" : "text-red-600")}>
          Relatively {v.is_relatively_cheap ? "cheap" : "expensive"} on {loss ? "price to sales" : "PEG and sector P/E"}.
        </p>
      )}
      <div className="mt-2 grid grid-cols-2 gap-x-6 gap-y-0.5">
        {rows.map(([name, value, color]) => (
          <div key={name} className="flex justify-between border-b border-slate-100 py-0.5">
            <span className="text-slate-900">{name}</span>
            <span className={color}>{value}</span>
          </div>
        ))}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        {byBook ? "Banks and insurers are judged on price to book, because growth formulas overstate them. " : ""}
        {!byBook && (v.growth_rate === null
          ? "No analyst growth estimate. "
          : `EPS growth used ${v.growth_used}% (analyst ${
              v.growth_basis === "long_term" ? "long-term" : "next-year"
            } estimate ${v.growth_rate.toFixed(1)}%${v.growth_used !== v.growth_rate ? ", cut back" : ""}). `)}
        {!byBook &&
          `AAA bond yield ${v.aaa_yield.toFixed(2)}%${v.aaa_yield_is_default ? " (default, live yield unavailable)" : ""}. Fair value is a rough Graham formula that runs high for fast growers. `}
        Information only: it does not change the strategy ranking.
      </p>
    </Section>
  );
}
