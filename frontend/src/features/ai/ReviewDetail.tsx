import { TAG_LABELS } from "./tones";
import type { AiNewsItem, AiOpinion } from "./types";
import { usedNews } from "./usedNews";

/** The full opinion on one pick, the headlines it used first. The summary is shown by the caller. */
export function ReviewDetail({
  opinion,
  news,
  hideNews = false,
}: {
  opinion: AiOpinion;
  news: AiNewsItem[];
  /** True when the page already shows the headlines outside the review. */
  hideNews?: boolean;
}) {
  const used = usedNews(opinion, news);
  return (
    <div className="mt-2 space-y-1">
      {!hideNews && <News items={used} />}
      <Line label="Risk Tags" text={(opinion.risk_tags ?? []).map((t) => TAG_LABELS[t] ?? t).join(", ")} />
      <Line label="Company Health" text={opinion.business} />
      <Line label="Trade Setup" text={opinion.contract} />
      <Points label="Strengths" items={opinion.bull_case} />
      <Points label="Concerns" items={opinion.bear_case} />
      <Points label="Key Risks" items={opinion.risks} />
      <Points label="Missing Data" items={opinion.data_gaps} />
      <Unverified figures={opinion.unverified_figures} />
    </div>
  );
}

export function News({ items }: { items: AiNewsItem[] }) {
  return items.length > 0 ? (
    <div className="pb-1">
      <p className="font-medium">News</p>
      <Headlines items={items} />
    </div>
  ) : null;
}

function Headlines({ items }: { items: AiNewsItem[] }) {
  return (
    <ul className="list-disc pl-5 text-xs">
      {items.map((n) => (
        <li key={n.id}>
          <a href={n.url} target="_blank" rel="noreferrer noopener" className="text-indigo-600 hover:underline">
            {n.title}
          </a>
          <span className="text-gray-500"> {[n.publisher, n.published].filter(Boolean).join(", ")}</span>
        </li>
      ))}
    </ul>
  );
}

export function Line({ label, text }: { label: string; text: string }) {
  return text ? (
    <p>
      <span className="font-medium">{label}: </span>
      {text}
    </p>
  ) : null;
}

export function Points({ label, items }: { label: string; items: string[] }) {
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

export function Unverified({ figures }: { figures: number[] }) {
  return figures.length > 0 ? (
    <p className="text-xs text-amber-800">
      Check these figures, which are not in the data the AI was given: {figures.join(", ")}.
    </p>
  ) : null;
}
