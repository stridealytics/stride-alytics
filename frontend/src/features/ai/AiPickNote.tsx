import { Sparkles } from "lucide-react";

import { extractErrorMessage } from "../../api/errors";
import { Badge, Button } from "../../components/ui";
import { useAiReviewPick, useAiTopPicks } from "./hooks";
import { Recommendations, Why } from "./Recommendations";
import { News, ReviewDetail } from "./ReviewDetail";
import { verdictBadge } from "./tones";
import type { AiRules, AiTopPicks } from "./types";
import { usedNews } from "./usedNews";

/**
 * One pick's AI review: the two recommendations, then the rest on request. Renders nothing for a
 * pick without one. With `detail` (the Analyze page) the headlines and the reasons stay visible.
 */
export function AiPickNote({
  symbol,
  className = "",
  detail = false,
  live,
  paused,
}: {
  symbol: string;
  className?: string;
  detail?: boolean;
  /** Today's ranking, where the page has it, in place of the one saved with the review. */
  live?: AiRules;
  paused?: boolean;
}) {
  const data = useAiTopPicks().data;
  const review = data?.reviews.find((r) => r.symbol === symbol);
  if (!data || !review) return null;
  const { opinion, verdict } = review;
  if (!opinion || !verdict) {
    return <FailedNote symbol={symbol} error={review.error} data={data} className={className} />;
  }
  const badge = verdictBadge(opinion, verdict);
  return (
    <section className={`space-y-2 text-sm ${detail ? "" : "border-t border-gray-200 pt-2"} ${className}`}>
      <p className="flex items-center gap-2">
        <span className="font-medium text-violet-700">
          <Sparkles aria-hidden className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />
          AI Review
        </span>
        <Badge tone={badge.tone}>{badge.label}</Badge>
      </p>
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
        <ReviewDetail opinion={opinion} news={review.news} summary={opinion.summary} hideNews={detail} />
        {!detail && <Why opinion={opinion} live={live} paused={paused} />}
      </details>
    </section>
  );
}

function FailedNote({
  symbol,
  error,
  data,
  className,
}: {
  symbol: string;
  error: string | null;
  data: AiTopPicks;
  className: string;
}) {
  const run = useAiReviewPick(symbol);
  return (
    <div className={`border-t border-gray-200 pt-2 text-sm ${className}`}>
      <div className="flex items-center gap-2">
        <span className="font-medium text-violet-700">
          <Sparkles aria-hidden className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />
          AI Review
        </span>
        <Badge tone="gray">Failed</Badge>
        {data.enabled && (
          <Button
            size="sm"
            variant="secondary"
            className="ml-auto"
            aria-label={`Run AI Review for ${symbol}`}
            loading={run.isPending || (run.isSuccess && data.running)}
            disabled={data.running}
            onClick={() => run.mutate()}
          >
            <Sparkles aria-hidden className="mr-1 h-3.5 w-3.5" />
            Run AI Review
          </Button>
        )}
      </div>
      <p className="mt-1 text-xs text-gray-500">
        {run.isError ? extractErrorMessage(run.error, "Could not start the review.") : error}
      </p>
    </div>
  );
}
