import type { AiNewsItem, AiOpinion } from "./types";

/** The headlines the opinion used. */
export const usedNews = (opinion: AiOpinion, news: AiNewsItem[]) =>
  news.filter((n) => opinion.news_ids.includes(n.id));
