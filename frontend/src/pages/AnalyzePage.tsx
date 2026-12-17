import { useParams } from "react-router-dom";

import { extractErrorMessage } from "../api/errors";
import { AddToWatchlist } from "../components/analysis/AddToWatchlist";
import {
  DatesCard,
  GateCard,
  PortfolioCard,
  RegimeCard,
  RelativeStrengthCard,
  StrategyCard,
  TechnicalsCard,
} from "../components/analysis/AnalysisCards";
import { TickerSearch } from "../components/search/TickerSearch";
import { Button } from "../components/ui";
import { useTickerAnalysis } from "../hooks/queries";
import type { TickerAnalysis } from "../types";
import { fmtCompactUsd } from "../utils";
import { toSymbol } from "../utils/symbolSearch";

function Quote({ a }: { a: TickerAnalysis }) {
  const { price, change_percent: change, market_cap: cap, sector, data } = a.quote;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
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
          {data.as_of && (
            <span className="text-xs text-slate-500">
              as of {new Date(data.as_of).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short", timeZone: "America/New_York" })} ET
            </span>
          )}
        </p>
      </div>
      <AddToWatchlist symbol={a.symbol} />
    </div>
  );
}

/** `/analyze` shows the search; `/analyze/:symbol` adds the review-only analysis. */
export function AnalyzePage() {
  const symbol = toSymbol(useParams().symbol ?? "");
  const query = useTickerAnalysis(symbol);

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
      {search}
      {query.isLoading && (
        <p role="status" className="text-sm text-slate-600">
          Analyzing {symbol}… This can take up to a minute if the server was asleep.
        </p>
      )}
      {query.isError && (
        <div role="alert" className="space-y-2 rounded-lg border border-gray-300 bg-gray-100 px-4 py-3 text-sm">
          <p>{extractErrorMessage(query.error)}</p>
          <Button variant="secondary" onClick={() => void query.refetch()}>
            Retry
          </Button>
        </div>
      )}
      {query.data && (
        <>
          <Quote a={query.data} />
          <GateCard a={query.data} />
          <div className="grid gap-3 lg:grid-cols-2">
            <TechnicalsCard a={query.data} />
            <div className="space-y-3">
              <RelativeStrengthCard a={query.data} />
              <div className="grid grid-cols-2 gap-3">
                <DatesCard a={query.data} />
                <RegimeCard a={query.data} />
              </div>
            </div>
            <PortfolioCard a={query.data} />
          </div>
          <StrategyCard a={query.data} />
        </>
      )}
    </div>
  );
}
