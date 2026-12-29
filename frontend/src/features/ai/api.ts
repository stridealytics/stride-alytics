import client from "../../api/client";
import type { AiTopPicks } from "./types";

interface Envelope<T> {
  success: boolean;
  data: T;
}

export const aiApi = {
  topPicks: () => client.get<Envelope<AiTopPicks>>("/ai/top-picks").then((r) => r.data.data),
  reviewTopPicks: () =>
    client.post<Envelope<{ total: number }>>("/ai/top-picks").then((r) => r.data.data),
  reviewPick: (symbol: string) =>
    client
      .post<Envelope<{ total: number }>>(`/ai/top-picks/${encodeURIComponent(symbol)}`)
      .then((r) => r.data.data),
};
