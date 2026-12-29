import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { aiApi } from "./api";

const KEY = ["ai", "top-picks"];

/** Polls while a review is running. */
export const useAiTopPicks = () =>
  useQuery({
    queryKey: KEY,
    queryFn: () => aiApi.topPicks(),
    refetchInterval: (query) => (query.state.data?.running ? 5000 : false),
  });

export const useAiReviewTopPicks = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => aiApi.reviewTopPicks(),
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  });
};

/** Reviews one ticker only. */
export const useAiReviewPick = (symbol: string) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => aiApi.reviewPick(symbol),
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  });
};
