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
  /** Numbers in the text that were not in the data the AI was given. */
  unverified_figures: number[];
  /** The model's own choice. These three are missing from reviews made before it was asked. */
  suggestion?: AiSuggestion | null;
  your_rules?: AiRules | null;
  has_contract?: boolean;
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
}

export interface AiComparison {
  summary: string;
  strongest: string[];
  weakest: string[];
  overlaps: string[];
  unverified_figures: number[];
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
  comparison: AiComparison | null;
  /** Current top ten picks without a review. */
  unreviewed: string[];
}
