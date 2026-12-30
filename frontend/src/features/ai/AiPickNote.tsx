import { Sparkles } from "lucide-react";

import { Badge } from "../../components/ui";
import type { PickList } from "../../types";
import { fmtDay } from "../../utils";
import { entryNow } from "./choice";
import { Changes, EntryBadge } from "./Daily";
import { useAiTopPicks } from "./hooks";
import { Recommendations, Why } from "./Recommendations";
import { News, ReviewDetail } from "./ReviewDetail";
import { RunReviewButton } from "./RunReviewButton";
import { Summary } from "./Summary";
import { LABELS, TONES } from "./tones";
import type { AiRules } from "./types";
import { usedNews } from "./usedNews";

/**
 * One pick's AI review: the two recommendations, then the rest on request. With `detail` (the
 * Analyze page) the headlines and the reasons stay visible. A pick card passes `contract`, and
 * then says why there is no review and offers one; without it nothing is rendered.
 */
export function AiPickNote({
  symbol,
  className = "",
  detail = false,
  live,
  paused,
  list = "weekly",
  contract,
}: {
  symbol: string;
  list?: PickList;
  className?: string;
  detail?: boolean;
  /** Today's ranking, where the page has it, in place of the one saved with the review. */
  live?: AiRules;
  paused?: boolean;
  /** Whether the pick has a contract, which is what gets reviewed. */
  contract?: boolean;
}) {
  const data = useAiTopPicks(list).data;
  if (!data) return null;
  const review = [...data.reviews, ...(data.others ?? [])].find((r) => r.symbol === symbol);
  const unboxed = `border-t border-gray-200 pt-2 text-sm ${className}`;
  const button = data.enabled && <RunReviewButton symbol={symbol} running={data.running} list={list} />;
  if (!review) {
    if (contract === undefined || !data.enabled) return null;
    const why = !contract
      ? "No AI Review: No Contract"
      : data.top_symbols?.includes(symbol)
        ? "No AI Review: Not Reviewed Yet"
        : "Not In The Top 10";
    return (
      <div className={`flex items-center gap-2 ${unboxed}`}>
        <Sparkles aria-hidden className="h-3.5 w-3.5 text-violet-700" />
        <p className="text-xs text-gray-500">{why}</p>
        {contract && button}
      </div>
    );
  }
  const { opinion, verdict } = review;
  if (!opinion || !verdict) {
    return (
      <div className={unboxed}>
        <div className="flex items-center gap-2">
          <Title />
          <Badge tone="gray">Failed</Badge>
          {button}
        </div>
        <p className="mt-1 text-xs text-gray-500">{review.error}</p>
      </div>
    );
  }
  const entry = entryNow(opinion.entry, paused);
  return (
    <section className={`space-y-2 text-sm ${detail ? "" : "border-t border-gray-200 pt-2"} ${className}`}>
      <div className="flex flex-wrap items-center gap-2">
        <Title />
        <Badge tone={TONES[verdict]}>{LABELS[verdict]}</Badge>
        {entry && <EntryBadge entry={entry} />}
        {opinion.score != null && <span className="text-xs text-gray-500">Score {opinion.score}/10</span>}
      </div>
      {entry?.reason && <p className="text-xs text-gray-600">{entry.reason}</p>}
      {review.changes && <Changes changes={review.changes} opinion={opinion} />}
      {opinion.carried_from && !review.outdated && (
        <div className="flex items-center gap-2">
          <p className="text-xs text-gray-500">Reviewed {fmtDay(opinion.carried_from)}</p>
          {button}
        </div>
      )}
      {review.outdated && (
        <div className="flex items-center gap-2">
          <p className="text-xs text-amber-800">Contract Changed Since This Review</p>
          {button}
        </div>
      )}
      {detail && <Summary verdict={verdict} text={opinion.summary} />}
      <Recommendations symbol={symbol} opinion={opinion} live={live} paused={paused} />
      {detail && (
        <>
          <Why opinion={opinion} live={live} paused={paused} />
          <News items={usedNews(opinion, review.news)} />
        </>
      )}
      <details className="group">
        <summary className="cursor-pointer text-xs text-indigo-600">
          <span className="group-open:hidden">Show Full Review</span>
          <span className="hidden group-open:inline">Hide Full Review</span>
        </summary>
        {!detail && (
          <div className="mt-2">
            <Summary verdict={verdict} text={opinion.summary} />
          </div>
        )}
        <ReviewDetail opinion={opinion} news={review.news} hideNews={detail} />
        {!detail && <Why opinion={opinion} live={live} paused={paused} />}
      </details>
    </section>
  );
}

function Title() {
  return (
    <span className="font-medium text-violet-700">
      <Sparkles aria-hidden className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />
      AI Review
    </span>
  );
}
