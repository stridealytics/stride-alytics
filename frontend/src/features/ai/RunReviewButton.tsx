import { Sparkles } from "lucide-react";

import { extractErrorMessage } from "../../api/errors";
import { Button } from "../../components/ui";
import type { PickList } from "../../types";
import { useAiReviewPick } from "./hooks";

/** Reviews one ticker. */
export function RunReviewButton({
  symbol,
  running,
  list = "weekly",
}: {
  symbol: string;
  running: boolean;
  list?: PickList;
}) {
  const run = useAiReviewPick(symbol, list);
  return (
    <span className="ml-auto flex items-center gap-2">
      {run.isError && (
        <span role="alert" className="text-xs text-red-600">
          {extractErrorMessage(run.error, "Could not start the review.")}
        </span>
      )}
      <Button
        size="sm"
        variant="secondary"
        aria-label={`Run AI Review for ${symbol}`}
        loading={run.isPending || (run.isSuccess && running)}
        disabled={running}
        onClick={() => run.mutate()}
      >
        <Sparkles aria-hidden className="mr-1 h-3.5 w-3.5" />
        Run AI Review
      </Button>
    </span>
  );
}
