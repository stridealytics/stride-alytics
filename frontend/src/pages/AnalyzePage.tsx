import { useParams } from "react-router-dom";

import { extractErrorMessage } from "../api/errors";
import { AddToWatchlist } from "../components/analysis/AddToWatchlist";
import {
  GateCard,
  PortfolioCard,
  RegimeCard,
  RelativeStrengthCard,
  StrategyCard,
  TechnicalsCard, ValuationCard,
} from "../components/analysis/AnalysisCards";
import { AiPickNote } from "../features/ai/AiPickNote";
import { RecommendedTrades } from "../components/analysis/RecommendedTrades";
import { TickerSearch } from "../components/search/TickerSearch";
import { useLiveQuote, useTickerAnalysis, type LiveQuote } from "../hooks/queries";
import type { TickerAnalysis } from "../types";
import { fmtCompactUsd, fmtDay } from "../utils";
import { isUsMarketOpen, quoteBadge } from "../utils/marketHours";
import { toSymbol } from "../utils/symbolSearch";
import { Spinner } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/ErrorState";

/** A live price this far from the analysis price gets a warning (percent). */
const DRIFT_WARNING_PERCENT = 2;

const BADGE_TONES = {
  green: "bg-green-100 text-green-800",
  slate: "bg-slate-100 text-slate-700",
  amber: "bg-amber-100 text-amber-800",
} as const;

interface LiveState {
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

function DriftBanner({ a, live }: { a: TickerAnalysis; live: LiveQuote | undefined }) {
  const base = a.quote.price;
  if (!live || !base) return null;
  const drift = (live.price / base - 1) * 100;
  if (Math.abs(drift) < DRIFT_WARNING_PERCENT) return null;
  return (
    <div role="status" className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900">
      Price moved {drift >= 0 ? "+" : ""}
      {drift.toFixed(1)}% since this analysis ({base.toFixed(2)} to {live.price.toFixed(2)}). Technicals and
      strategy ideas use completed daily bars and do not reflect this move; check strikes before acting.
    </div>
  );
}

/** `/analyze` shows the search; `/analyze/:symbol` adds the review-only analysis. */
export function AnalyzePage() {
  const symbol = toSymbol(useParams().symbol ?? "");
  const query = useTickerAnalysis(symbol);
  const liveQuery = useLiveQuote(symbol);
  const live: LiveState = {
    quote: liveQuery.data,
    updatedAt: liveQuery.dataUpdatedAt,
    stale: liveQuery.isError && liveQuery.data !== undefined,
  };

  const search = (
    <TickerSearch
      label="Ticker or company name"
      placeholder="Ticker or company name"
      wrapperClassName="w-full max-w-lg"
      inputClassName="min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3"
      autoFocus={!symbol}
    />
  );

  if (!symbol) {
    return (
      <div className="flex flex-col items-center gap-4 py-12 text-center">
        <h1 className="text-2xl font-bold">Analyze a ticker</h1>
        <p className="text-sm text-slate-600">
          Trend, market gate, relative strength, your exposure and upcoming dates.
        </p>
        {search}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        {search}
        {query.data && <AddToWatchlist symbol={query.data.symbol} />}
      </div>
      {query.isLoading && (
        <Spinner page label={`Analyzing ${symbol}…`} />
      )}
      {query.isError && (
        <ErrorState page onRetry={() => void query.refetch()}>{extractErrorMessage(query.error)}</ErrorState>
      )}
      {query.data && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <Quote a={query.data} live={live} />
            <RegimeCard a={query.data} />
          </div>
          <DriftBanner a={query.data} live={live.quote} />
          <GateCard a={query.data} />
          {/* Advisory only, and only for a ticker in this week's top ten; renders nothing otherwise. */}
          <AiPickNote
            symbol={query.data.symbol}
            className="rounded-xl border bg-white px-4 !pt-3 pb-3 shadow-sm"
          />
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="space-y-3">
              <TechnicalsCard a={query.data} />
              <ValuationCard a={query.data} />
              <RelativeStrengthCard a={query.data} />
              <PortfolioCard a={query.data} />
            </div>
            <RecommendedTrades a={query.data} />
          </div>
          <StrategyCard a={query.data} />
        </>
      )}
    </div>
  );
}
