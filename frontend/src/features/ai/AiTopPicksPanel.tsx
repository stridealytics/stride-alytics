import { useState } from "react";

import { extractErrorMessage } from "../../api/errors";
import { useAiReviewTopPicks, useAiTopPicks } from "./hooks";
import { Badge, Button, Card } from "../../components/ui";
import type { AiPickReview, AiVerdict } from "./types";

const TONES: Record<AiVerdict, "green" | "yellow" | "red"> = {
  support: "green",
  caution: "yellow",
  avoid: "red",
};

/** The AI's opinion on the top ten picks. It changes nothing above it, and starts closed. */
export function AiTopPicksPanel() {
  const [open, setOpen] = useState(false);
  const query = useAiTopPicks();
  const review = useAiReviewTopPicks();
  const data = query.data;
  if (!data) return null;

  return (
    <Card
      title="AI view of the top 10"
      subtitle="A second opinion from an AI model. It changes no pick, rank or rule, and it can be wrong."
      actions={
        <>
          <Button size="sm" variant="secondary" onClick={() => setOpen(!open)}>
            {open ? "Hide" : "Show"}
          </Button>
          {data.enabled && (
            <Button size="sm" loading={review.isPending || data.running} onClick={() => review.mutate()}>
              Review top 10 now
            </Button>
          )}
        </>
      }
    >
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
      {!open ? (
        <p className="text-sm text-gray-500">
          {data.reviewed_at
            ? `Last reviewed ${new Date(data.reviewed_at).toLocaleString()}. Hidden until you choose Show.`
            : "Not reviewed yet."}
        </p>
      ) : (
        <div className="space-y-3">
          {data.model && (
            <p className="text-xs text-gray-500">
              {data.source === "auto" ? "Weekly review" : "Your review"} by {data.model}. News is headlines only.
            </p>
          )}
          {data.unreviewed.length > 0 && data.reviews.length > 0 && (
            <p className="text-xs text-amber-800">No review yet for {data.unreviewed.join(", ")}.</p>
          )}
          {data.comparison && (
            <div className="rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm">
              <p className="whitespace-pre-line">{data.comparison.summary}</p>
              <Line label="Strongest" text={data.comparison.strongest.join(", ")} />
              <Line label="Weakest" text={data.comparison.weakest.join(", ")} />
              <Points label="Shared risks" items={data.comparison.overlaps} />
              <Unverified figures={data.comparison.unverified_figures} />
            </div>
          )}
          {data.reviews.map((r) => (
            <Review key={r.symbol} review={r} />
          ))}
        </div>
      )}
    </Card>
  );
}

function Review({ review: { symbol, verdict, error, opinion, news } }: { review: AiPickReview }) {
  if (!opinion || !verdict) {
    return <p className="text-sm text-gray-500">{`${symbol}: ${error ?? "No review."}`}</p>;
  }
  const used = news.filter((n) => opinion.news_ids.includes(n.id));
  return (
    <details className="rounded-lg border border-gray-200 p-3 text-sm">
      <summary className="cursor-pointer">
        <span className="mr-2 font-semibold">{symbol}</span>
        <Badge tone={TONES[verdict]}>{verdict}</Badge>
        <span className="ml-2 text-gray-700">{opinion.summary}</span>
      </summary>
      <div className="mt-2 space-y-1">
        <Line label="Business" text={opinion.business} />
        <Line label="Contract" text={opinion.contract} />
        <Points label="For" items={opinion.bull_case} />
        <Points label="Against" items={opinion.bear_case} />
        <Points label="Risks" items={opinion.risks} />
        <Points label="Missing data" items={opinion.data_gaps} />
        {used.length > 0 && (
          <ul className="list-disc pl-5 text-xs">
            {used.map((n) => (
              <li key={n.id}>
                <a href={n.url} target="_blank" rel="noreferrer noopener" className="text-indigo-600 hover:underline">
                  {n.title}
                </a>
                <span className="text-gray-500"> {[n.publisher, n.published].filter(Boolean).join(", ")}</span>
              </li>
            ))}
          </ul>
        )}
        <Unverified figures={opinion.unverified_figures} />
      </div>
    </details>
  );
}

function Line({ label, text }: { label: string; text: string }) {
  return text ? (
    <p>
      <span className="font-medium">{label}: </span>
      {text}
    </p>
  ) : null;
}

function Points({ label, items }: { label: string; items: string[] }) {
  return items.length > 0 ? (
    <div>
      <p className="font-medium">{label}</p>
      <ul className="list-disc pl-5">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  ) : null;
}

function Unverified({ figures }: { figures: number[] }) {
  return figures.length > 0 ? (
    <p className="text-xs text-amber-800">
      Check these figures, which are not in the data the AI was given: {figures.join(", ")}.
    </p>
  ) : null;
}
