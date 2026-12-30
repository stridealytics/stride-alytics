import { ChevronDown, Sparkles } from "lucide-react";
import { useState } from "react";

import { extractErrorMessage } from "../../api/errors";
import { Badge, Button, Card } from "../../components/ui";
import type { PickList } from "../../types";
import { fmtDay } from "../../utils";
import { Changes, EntryBadge } from "./Daily";
import { useAiReviewTopPicks, useAiTopPicks } from "./hooks";
import { aiChoice } from "./choice";
import { Why } from "./Recommendations";
import { Line, Points, ReviewDetail, Unverified } from "./ReviewDetail";
import type { AiComparison, AiPickReview, AiVerdict } from "./types";
import { Summary } from "./Summary";
import { LABELS, TONES } from "./tones";

const VERDICTS = Object.keys(TONES) as AiVerdict[];

/** The AI's opinion on the top ten picks with a contract. It changes none, and starts collapsed. */
export function AiTopPicksPanel({ list = "weekly" }: { list?: PickList }) {
  const [open, setOpen] = useState(false);
  const query = useAiTopPicks(list);
  const review = useAiReviewTopPicks(list);
  const data = query.data;
  if (!data) return null;

  const failed = data.reviews.filter((r) => !r.verdict).length;
  const waiting = data.unreviewed.filter((s) => !data.reviews.some((r) => r.symbol === s));
  const enter = data.reviews.filter((r) => r.opinion?.entry?.timing === "enter_today").length;
  // With some picks missing the button reviews only those.
  const missing = data.reviews.some((r) => r.verdict) ? data.unreviewed.length : 0;

  return (
    <Card
      className="border-indigo-200"
      bodyClassName="space-y-3"
      title={
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex items-center gap-2 text-left"
        >
          <ChevronDown aria-hidden className={`h-4 w-4 transition-transform ${open ? "" : "-rotate-90"}`} />
          <Sparkles aria-hidden className="h-4 w-4 text-violet-700" />
          <span className="text-violet-700">AI Review: Top 10</span>
        </button>
      }
      subtitle="A second opinion from an AI model. It changes no pick, rank or rule, and it can be wrong."
      actions={
        data.enabled && (
          <Button
            size="sm"
            loading={review.isPending || data.running}
            disabled={data.reviewable === 0}
            onClick={() => review.mutate()}
          >
            {missing > 0 ? `Review ${missing} Missing` : "Review Top 10 Now"}
          </Button>
        )
      }
    >
      <div className="flex flex-wrap items-center gap-2 text-sm text-gray-500">
        {VERDICTS.map((verdict) => {
          const count = data.reviews.filter((r) => r.verdict === verdict).length;
          return count ? (
            <Badge key={verdict} tone={TONES[verdict]}>
              {count} {LABELS[verdict]}
            </Badge>
          ) : null;
        })}
        {failed > 0 && <Badge tone="gray">{failed} Failed</Badge>}
        {enter > 0 && <Badge tone="blue">{enter} Enter Today</Badge>}
        <span>
          {data.reviewed_at
            ? `${data.source !== "auto" ? "Your review" : list === "daily" ? "Daily review" : "Weekly review"}, ${new Date(data.reviewed_at).toLocaleString()}`
            : "Not reviewed yet."}
        </span>
      </div>
      {data.running && (
        <p role="status" className="text-sm text-gray-600">
          Reviewing {data.done} of {data.total}. This takes a few minutes.
        </p>
      )}
      {review.isError && (
        <p role="alert" className="text-sm text-red-600">
          {extractErrorMessage(review.error, "Could not start the review.")}
        </p>
      )}
      {!data.enabled && (
        <p className="text-sm text-gray-600">The AI review is off. Add GEMINI_API_KEY to switch it on.</p>
      )}
      {open && (
        <div className="space-y-3">
          {data.comparison && <Compared comparison={data.comparison} />}
          <ul className="divide-y divide-gray-200 rounded-lg border border-gray-200">
            {data.reviews.map((r) => (
              <Review key={r.symbol} review={r} />
            ))}
            {waiting.map((symbol) => (
              <Row key={symbol} symbol={symbol} note="Not reviewed yet." />
            ))}
          </ul>
          {data.model && (
            <p className="text-xs text-gray-500">
              By {data.model}. News is headlines only. Open a ticker for the full review.
            </p>
          )}
        </div>
      )}
    </Card>
  );
}

function Compared({ comparison }: { comparison: AiComparison }) {
  return (
    <div className="rounded-lg bg-indigo-50 p-3 text-sm">
      <p className="whitespace-pre-line">{comparison.summary}</p>
      <Line label="Strongest" text={comparison.strongest.join(", ")} />
      <Line label="Weakest" text={comparison.weakest.join(", ")} />
      <Line label="Compared" text={(comparison.symbols ?? []).join(", ")} />
      <Points label="Shared Risks" items={comparison.overlaps} />
      <Unverified figures={comparison.unverified_figures} />
    </div>
  );
}

/** A ticker without a review to open. */
function Row({ symbol, note }: { symbol: string; note: string }) {
  return (
    <li className="flex gap-3 p-3 text-sm">
      <span className="w-14 flex-shrink-0 font-semibold">{symbol}</span>
      <span className="text-gray-500">{note}</span>
    </li>
  );
}

function Review({ review }: { review: AiPickReview }) {
  const { symbol, verdict, error, opinion, news, outdated, changes } = review;
  if (!opinion || !verdict) return <Row symbol={symbol} note={error ?? "No review."} />;
  const rules = opinion.your_rules;
  const choice = aiChoice(opinion.suggestion, !!rules?.paused);
  return (
    <li>
      <details className="p-3 text-sm">
        <summary className="flex cursor-pointer items-start gap-3">
          <span className="w-14 flex-shrink-0 font-semibold">{symbol}</span>
          <span className="flex w-36 flex-shrink-0 flex-col items-start gap-1 whitespace-nowrap">
            <Badge tone={TONES[verdict]}>{LABELS[verdict]}</Badge>
            {opinion.entry && <EntryBadge entry={opinion.entry} />}
          </span>
          <span className="min-w-0 flex-1 text-gray-700">
            <Summary verdict={verdict} text={opinion.summary} />
            {opinion.entry?.reason && <span className="mt-1 block text-xs text-gray-600">{opinion.entry.reason}</span>}
            {changes && <Changes changes={changes} opinion={opinion} />}
            {opinion.carried_from && !outdated && (
              <span className="block text-xs text-gray-500">Reviewed {fmtDay(opinion.carried_from)}</span>
            )}
            {(opinion.score != null || outdated) && (
              <span className="mt-1 block text-xs">
                {opinion.score != null && <span className="mr-2 text-gray-500">Score {opinion.score}/10</span>}
                {outdated && <span className="text-amber-800">Contract Changed Since This Review</span>}
              </span>
            )}
            {rules && (
              <span className="mt-1 block text-xs text-gray-500">
                Your Rules:{" "}
                <span className="font-medium text-gray-800">
                  {rules.paused ? "Wait" : (rules.strategy ?? "No Ranking")}
                </span>
                {" · "}AI View:{" "}
                <span className="font-medium text-violet-800">{choice?.strategy ?? "No Suggestion"}</span>
              </span>
            )}
          </span>
        </summary>
        <ReviewDetail opinion={opinion} news={news} />
        <Why opinion={opinion} />
      </details>
    </li>
  );
}
