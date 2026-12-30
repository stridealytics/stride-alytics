import type { ReactNode } from "react";

import { RecommendedTrades } from "../components/analysis/RecommendedTrades";
import { TickerHeader } from "../components/analysis/TickerHeader";
import { Spinner } from "../components/ui/Spinner";
import { useListPicks, useLiveQuote, useTickerAnalysis } from "../hooks/queries";
import type { PickList } from "../types";
import { SLUGS } from "../utils/ideaStrategies";

/** The ticker a strategy page is about, from the pick or the link; "" when neither says. */
function useStrategyTicker(pickId: string | null, symbol: string | null, list: PickList) {
  const picks = useListPicks(list);
  const ticker = (picks.data?.data.find((p) => p.id === pickId)?.symbol ?? symbol ?? "").toUpperCase();
  return { picks, ticker };
}

/** The ticker header of the Analyze page; nothing without a ticker or its data. */
export function StrategyTickerHeader({
  pickId,
  symbol,
  list = "weekly",
}: {
  pickId: string | null;
  symbol: string | null;
  list?: PickList;
}) {
  const { ticker } = useStrategyTicker(pickId, symbol, list);
  const analysis = useTickerAnalysis(ticker);
  const quote = useLiveQuote(ticker);
  // A partial answer (no quote or regime) has nothing to head the page with.
  if (!analysis.data?.quote || !analysis.data.regime) return null;
  const live = {
    quote: quote.data,
    updatedAt: quote.dataUpdatedAt,
    stale: quote.isError && quote.data !== undefined,
  };
  return <TickerHeader a={analysis.data} live={live} />;
}

/**
 * The strategy's trade for one ticker, priced as on the Analyze page. The ticker comes from the
 * weekly pick or the link; `sample` is shown, with the reason, when there is no real trade.
 */
export function StrategyLiveTrade({
  slug,
  pickId,
  symbol,
  sample,
  list = "weekly",
}: {
  slug: string;
  pickId: string | null;
  symbol: string | null;
  sample: (reason: string) => ReactNode;
  list?: PickList;
}) {
  const { picks, ticker } = useStrategyTicker(pickId, symbol, list);
  const name = Object.keys(SLUGS).find((n) => SLUGS[n] === slug);
  const analysis = useTickerAnalysis(name ? ticker : "");

  if (pickId && picks.isLoading) return <Spinner label="Loading your pick…" />;
  if (!ticker) return <>{sample("Open a ticker on Analyze to see live prices.")}</>;
  if (!name) return <>{sample(`Live trades are not built for this strategy, so this is not ${ticker}.`)}</>;
  if (analysis.isLoading) return <Spinner label={`Loading ${ticker} prices…`} />;
  if (!analysis.data) return <>{sample(`Live data for ${ticker} could not be loaded.`)}</>;
  return <RecommendedTrades a={analysis.data} only={name} fallback={sample} />;
}
