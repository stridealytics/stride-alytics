import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { PickList } from "../../types";
import { aiApi } from "./api";

const KEY = ["ai", "top-picks"];
const keyFor = (list: PickList) => (list === "daily" ? [...KEY, list] : [...KEY, "weekly"]);
/** Weekly is the default, so only daily is named in a request. */
const named = (list: PickList): [] | ["daily"] => (list === "daily" ? ["daily"] : []);

/** Polls while a review is running. */
export const useAiTopPicks = (list: PickList = "weekly") =>
  useQuery({
    queryKey: keyFor(list),
    queryFn: () => aiApi.topPicks(...named(list)),
    refetchInterval: (query) => (query.state.data?.running ? 5000 : false),
  });

export const useAiReviewTopPicks = (list: PickList = "weekly") => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => aiApi.reviewTopPicks(...named(list)),
    // Both lists: only one review runs at a time.
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  });
};

/** Reviews one ticker only. */
export const useAiReviewPick = (symbol: string, list: PickList = "weekly") => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => aiApi.reviewPick(symbol, ...named(list)),
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  });
};
