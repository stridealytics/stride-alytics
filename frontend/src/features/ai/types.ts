/** Wire types of `/api/v1/ai/*`. Advisory only: none of it feeds a score, rank or trade. */

export type AiVerdict = "support" | "caution" | "avoid";

/** The app's own formula ranking, not the model's. */
export interface AiRules {
  paused: boolean;
  strategy: string | null;
  score: number | null;
  ranked: { strategy: string; score: number }[];
  as_of?: string;
}

export interface AiSuggestion {
  strategy: string;
  reason: string;
  change_my_view: string;
}

/** Daily picks only: whether today is a day to open the trade. */
export interface AiEntry {
  timing: "enter_today" | "wait";
  reason: string;
}

/** Daily picks only: how the review differs from the ticker's last one. */
export interface AiChanges {
  since: string;
  verdict_was: AiVerdict | null;
  score_was: number | null;
  new_risks: string[];
  cleared_risks: string[];
}

export interface AiOpinion {
  verdict: AiVerdict;
  summary: string;
  business: string;
  contract: string;
  bull_case: string[];
  bear_case: string[];
  risks: string[];
  data_gaps: string[];
  news_ids: number[];
  /** 1 to 10. This and the tags are missing from older reviews. */
  score?: number | null;
  risk_tags?: string[];
  /** Numbers in the text that were not in the data the AI was given. */
  unverified_figures: number[];
  /** The model's own choice. These three are missing from reviews made before it was asked. */
  suggestion?: AiSuggestion | null;
  your_rules?: AiRules | null;
  entry?: AiEntry | null;
  /** The day the model was asked, when an unchanged review was copied from it. */
  carried_from?: string;
}

export interface AiNewsItem {
  id: number;
  title: string;
  url: string;
  publisher: string;
  published: string;
}

export interface AiPickReview {
  symbol: string;
  verdict: AiVerdict | null;
  error: string | null;
  opinion: AiOpinion | null;
  news: AiNewsItem[];
  /** The pick's contract has changed since this review. */
  outdated?: boolean;
  changes?: AiChanges | null;
}

export interface AiComparison {
  summary: string;
  strongest: string[];
  weakest: string[];
  overlaps: string[];
  unverified_figures: number[];
  /** The trades it compared. */
  symbols?: string[];
}

export interface AiTopPicks {
  enabled: boolean;
  running: boolean;
  done: number;
  total: number;
  week_of: string | null;
  source: "auto" | "manual" | null;
  model: string | null;
  reviewed_at: string | null;
  reviews: AiPickReview[];
  /** Reviews asked for by hand of picks outside the ten. */
  others: AiPickReview[];
  /** The ten: picks with a contract that are reviewed automatically. */
  top_symbols: string[];
  comparison: AiComparison | null;
  /** Top ten picks with a contract but no review of it. */
  unreviewed: string[];
  /** How many picks are in the ten: fewer when fewer have a contract. */
  reviewable: number;
}
