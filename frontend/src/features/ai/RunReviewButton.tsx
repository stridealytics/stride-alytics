import { Sparkles } from "lucide-react";

import { extractErrorMessage } from "../../api/errors";
import { Button } from "../../components/ui";
import { useAiReviewPick } from "./hooks";

/** Reviews one ticker. */
export function RunReviewButton({ symbol, running }: { symbol: string; running: boolean }) {
  const run = useAiReviewPick(symbol);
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
