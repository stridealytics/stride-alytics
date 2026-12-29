import { useParams } from "react-router-dom";

import { extractErrorMessage } from "../api/errors";
import { AddToWatchlist } from "../components/analysis/AddToWatchlist";
import {
  GateCard,
  PortfolioCard,
  RelativeStrengthCard,
  StrategyCard,
  TechnicalsCard, ValuationCard,
} from "../components/analysis/AnalysisCards";
import { AiPickNote } from "../features/ai/AiPickNote";
import { RecommendedTrades } from "../components/analysis/RecommendedTrades";
import { TickerHeader, type LiveState } from "../components/analysis/TickerHeader";
import { TickerSearch } from "../components/search/TickerSearch";
import { useLiveQuote, useTickerAnalysis, type LiveQuote } from "../hooks/queries";
import type { TickerAnalysis } from "../types";
import { toSymbol } from "../utils/symbolSearch";
import { Spinner } from "../components/ui/Spinner";
import { ErrorState } from "../components/ui/ErrorState";

/** A live price this far from the analysis price gets a warning (percent). */
const DRIFT_WARNING_PERCENT = 2;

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
          <GateCard a={query.data} />
          <TickerHeader a={query.data} live={live} />
          <DriftBanner a={query.data} live={live.quote} />
          {/* Advisory only, and only for a ticker in this week's top ten; renders nothing otherwise. */}
          <AiPickNote
            symbol={query.data.symbol}
            detail
            live={{
              paused: query.data.gate.entry_status === "paused",
              strategy: query.data.recommendations[0]?.strategy ?? null,
              score: query.data.recommendations[0]
                ? Math.round(query.data.recommendations[0].match_score)
                : null,
              ranked: query.data.recommendations.map((r) => ({ strategy: r.strategy, score: r.match_score })),
            }}
            className="rounded-xl border !border-slate-300 bg-slate-50 px-4 !pt-3 pb-3 shadow-sm"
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
