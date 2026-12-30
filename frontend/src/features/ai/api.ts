import client from "../../api/client";
import type { PickList } from "../../types";
import type { AiTopPicks } from "./types";

interface Envelope<T> {
  success: boolean;
  data: T;
}

const params = (list?: PickList) => (list === "daily" ? { params: { list } } : undefined);

export const aiApi = {
  topPicks: (list?: PickList) =>
    client.get<Envelope<AiTopPicks>>("/ai/top-picks", params(list)).then((r) => r.data.data),
  reviewTopPicks: (list?: PickList) =>
    client
      .post<Envelope<{ total: number }>>("/ai/top-picks", undefined, params(list))
      .then((r) => r.data.data),
  reviewPick: (symbol: string, list?: PickList) =>
    client
      .post<Envelope<{ total: number }>>(`/ai/top-picks/${encodeURIComponent(symbol)}`, undefined, params(list))
      .then((r) => r.data.data),
};
