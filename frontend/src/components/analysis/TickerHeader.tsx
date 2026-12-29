import { fmtCompactUsd, fmtDay } from "../../utils";
import type { LiveQuote } from "../../hooks/queries";
import type { TickerAnalysis } from "../../types";
import { isUsMarketOpen, quoteBadge } from "../../utils/marketHours";
import { RegimeCard } from "./AnalysisCards";

const BADGE_TONES = {
  green: "bg-green-100 text-green-800",
  slate: "bg-slate-100 text-slate-700",
  amber: "bg-amber-100 text-amber-800",
} as const;

export interface LiveState {
  quote: LiveQuote | undefined;
  updatedAt: number;
  /** The last refresh failed; `quote` is the last good price. */
  stale: boolean;
}

function Quote({ a, live }: { a: TickerAnalysis; live: LiveState }) {
  const { market_cap: cap, sector, data } = a.quote;
  const price = live.quote?.price ?? a.quote.price;
  const change = live.quote?.change_percent ?? a.quote.change_percent;
  const badge = live.quote ? quoteBadge(live.updatedAt, live.stale, isUsMarketOpen()) : null;
  const hasDates = a.catalysts_data.status !== "unavailable" && a.catalysts.length > 0;
  return (
    <div className="flex items-start gap-4">
      <div>
        <h1 className="text-2xl font-bold">
          {a.symbol}{" "}
          <span className="text-sm font-normal text-slate-600">
            {[a.company_name, sector, cap && fmtCompactUsd(cap)].filter(Boolean).join(" · ")}
          </span>
        </h1>
        <p>
          <strong className="text-xl">{price?.toFixed(2)}</strong>{" "}
          {change !== null && (
            <span className={change < 0 ? "text-red-700" : "text-green-700"}>
              {change >= 0 ? "+" : ""}
              {change.toFixed(2)}%
            </span>
          )}{" "}
          {badge ? (
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${BADGE_TONES[badge.tone]}`}
              title={badge.label === "Stale price" ? "The last refresh failed; this is the last price received." : undefined}
            >
              {badge.label} · {badge.time} ET{badge.closed && " · market closed"}
            </span>
          ) : (
            data.as_of && (
              <span className="text-xs text-slate-500">
                as of {new Date(data.as_of).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "America/New_York" })} ET
              </span>
            )
          )}
        </p>
      </div>
      {hasDates && (
        <div className="flex flex-col items-end gap-1.5">
          {a.catalysts.map((c) => (
            <span
              key={c.kind}
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                c.kind === "earnings"
                  ? "bg-amber-100 text-amber-800"
                  : "bg-blue-100 text-blue-800"
              }`}
            >
              {c.label}: <span className="font-semibold">{fmtDay(c.event_date)}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

/** The ticker's price, dates and the market regime, above its analysis or a strategy. */
export function TickerHeader({ a, live }: { a: TickerAnalysis; live: LiveState }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
      <Quote a={a} live={live} />
      <RegimeCard a={a} />
    </div>
  );
}
