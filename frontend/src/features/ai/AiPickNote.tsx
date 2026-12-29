import { Sparkles } from "lucide-react";

import { extractErrorMessage } from "../../api/errors";
import { Badge, Button } from "../../components/ui";
import { useAiReviewPick, useAiTopPicks } from "./hooks";
import { News, ReviewDetail } from "./ReviewDetail";
import { LABELS, TONES } from "./tones";
import type { AiTopPicks } from "./types";
import { usedNews } from "./usedNews";

/** One pick's AI opinion, at the foot of its card. Renders nothing for a pick without one. */
export function AiPickNote({
  symbol,
  className = "",
  newsVisible = false,
}: {
  symbol: string;
  className?: string;
  /** Keeps the headlines visible while the rest of the review is closed. */
  newsVisible?: boolean;
}) {
  const data = useAiTopPicks().data;
  const review = data?.reviews.find((r) => r.symbol === symbol);
  if (!data || !review) return null;
  if (!review.opinion || !review.verdict) {
    return <FailedNote symbol={symbol} error={review.error} data={data} className={className} />;
  }
  const note = (
    <details className={`border-t border-gray-200 pt-2 text-sm ${className}`}>
      <summary className="flex cursor-pointer items-center gap-2">
        <span className="font-medium text-violet-700">
          <Sparkles aria-hidden className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />
          AI Review
        </span>
        <Badge tone={TONES[review.verdict]}>{LABELS[review.verdict]}</Badge>
      </summary>
      <ReviewDetail opinion={review.opinion} news={review.news} summary={review.opinion.summary} />
    </details>
  );
  const news = usedNews(review.opinion, review.news);
  if (!newsVisible || news.length === 0) return note;
  // One section: every headline stays visible, the analysis expands and collapses below them.
  return (
    <section className={`space-y-2 text-sm ${className}`}>
      <p className="flex items-center gap-2">
        <span className="font-medium text-violet-700">
          <Sparkles aria-hidden className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />
          AI Review
        </span>
        <Badge tone={TONES[review.verdict]}>{LABELS[review.verdict]}</Badge>
      </p>
      <News items={news} />
      <details>
        <summary className="cursor-pointer text-xs text-indigo-600">Show Full Review</summary>
        <ReviewDetail opinion={review.opinion} news={review.news} summary={review.opinion.summary} hideNews />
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
