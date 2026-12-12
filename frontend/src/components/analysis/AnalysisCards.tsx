import type { ReactNode } from "react";

import type { DataStatus, TickerAnalysis } from "../../types";
import { classNames, fmtDay, fmtUsd } from "../../utils";

const DASH = "—";
const num = (v: number | null, digits = 2) => (v === null ? DASH : v.toFixed(digits));
const pct = (v: number | null) => (v === null ? DASH : `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`);
const levels = (v: number[]) => (v.length ? v.map((x) => x.toFixed(2)).join(" · ") : "None found");
function Section({ title, data, children }: { title: string; data?: DataStatus; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm tabular-nums">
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
  const { gate, regime } = a;
  const blocked = gate.rules.filter((r) => r.status === "blocked");
  const unverified = gate.rules.filter((r) => r.status === "not_evaluated" && r.message);
  const downtrend = blocked.some((r) => r.rule_id === "BR-010");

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
    <div role="status" className={classNames("space-y-1 rounded-lg border px-4 py-3 text-sm", tone)}>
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
      <p>
        {gate.entry_status === "contract_check_required"
          ? "Nothing is cleared until a specific contract passes the full gate."
          : "This page is for review only."}
      </p>
      <details>
        <summary className="cursor-pointer text-xs underline">Rule details</summary>
        <ul className="mt-1 space-y-0.5 text-xs">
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
  );
}

export function TechnicalsCard({ a }: { a: TickerAnalysis }) {
  const t = a.technicals;
  const m = t.moving_averages;
  const rows: [string, string][] = [
    ["SMA 20 / 50 / 200", [m.sma_20, m.sma_50, m.sma_200].map((v) => num(v)).join(" / ")],
    ["EMA 20 / 50 / 200", [m.ema_20, m.ema_50, m.ema_200].map((v) => num(v)).join(" / ")],
    ["RSI 14", num(t.rsi_14, 1)],
    ["MACD / signal", t.macd ? `${num(t.macd.line)} / ${num(t.macd.signal)}` : DASH],
    ["ADX 14", num(t.adx_14, 1)],
    ["ATR 14", t.atr_14 === null ? DASH : `${num(t.atr_14)} (${num(t.atr_percent, 1)}%)`],
    ["Bollinger position", num(t.bollinger_position)],
    [
      "30-day volatility",
      t.realized_vol_30d === null ? DASH : `${(t.realized_vol_30d * 100).toFixed(1)}%`,
    ],
    ["Support", levels(t.support)],
    ["Resistance", levels(t.resistance)],
  ];
  const title = t.trend === "unavailable" ? "Technicals" : `Technicals: ${t.trend} trend`;
  return (
    <Section title={title} data={t.data}>
      <table className="w-full">
        <tbody>
          {rows.map(([label, value]) => (
            <tr key={label} className="border-b border-slate-100 last:border-0">
              <th scope="row" className="py-1 text-left font-normal text-slate-600">
                {label}
              </th>
              <td className="py-1 text-right">{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

export function RelativeStrengthCard({ a }: { a: TickerAnalysis }) {
  const { periods, data } = a.relative_strength;
  const etf = periods[0]?.sector_etf ?? null;
  return (
    <Section title="Relative strength" data={data}>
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
              <td>{pct(p.ticker_return_pct)}</td>
              <td>{pct(p.spy_return_pct)}</td>
              <td>{pct(p.qqq_return_pct)}</td>
              {etf && <td>{pct(p.sector_return_pct)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

export function DatesCard({ a }: { a: TickerAnalysis }) {
  return (
    <Section title="Upcoming dates" data={a.catalysts_data.status === "unavailable" ? a.catalysts_data : undefined}>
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
    <Section title="Your portfolio">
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
    <Section title="Strategy ideas">
      <p className="text-slate-600">
        {paused
          ? "New trades are paused, so these are for review only and scores are hidden."
          : "The match score compares conditions. It is not a win probability."}
      </p>
      {a.recommendations_reason && <p className="mt-2">{a.recommendations_reason}</p>}
      <ol className="mt-2 space-y-2">
        {ideas.map((idea) => (
          <li key={idea.strategy} className="rounded border border-slate-200 px-3 py-2">
            <p className="font-semibold">
              {idea.rank}. {idea.strategy}
              {!paused && <span className="float-right">{Math.round(idea.match_score)} / 100</span>}
            </p>
            <p className="text-xs text-slate-500">
              {idea.availability === "limited" && "Limited in this regime. "}
              {idea.score_coverage < 100 && `Scored on ${idea.score_coverage}% of the factors.`}
            </p>
            <ul className="list-disc pl-5 text-slate-700">
              {idea.rationale.map((line) => (
                <li key={line}>{line}</li>
              ))}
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

export function RegimeCard({ a }: { a: TickerAnalysis }) {
  const r = a.regime;
  return (
    <Section title="Market regime" data={r.data}>
      <p>
        <strong>{r.state}</strong>
        {r.score !== null && ` (score ${r.score})`}
      </p>
      <p>VIX {num(r.vix, 1)}</p>
      {r.layer_split && (
        <p>
          Base/Growth split {r.layer_split.base}/{r.layer_split.growth}
        </p>
      )}
      <p>Layer used for this ticker: {a.layer === "base" ? "Base" : "Growth"}</p>
    </Section>
  );
}
