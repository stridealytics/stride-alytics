"""Review picks one at a time, then compare them. Shared by the backend and the scheduler.

Returns rows for the ``ai_reviews`` table and writes nothing else.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from app.ai import data as ai_data
from app.ai import rules as ai
from app.ai.llm import LLM, LLMError
from app.services.analysis_data import AnalysisData

log = logging.getLogger(__name__)


def _row(kind: str, run: dict[str, Any], llm: LLM, symbol: str, **values: Any) -> dict[str, Any]:
    return {
        **run,  # run_id, source, week_of
        "kind": kind,
        "symbol": symbol,
        "pick_id": None,
        "model": llm.model,
        "prompt_version": ai.PROMPT_VERSION,
        "input": {},
        "output": None,
        "verdict": None,
        "error": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        **values,
    }


def review_pick(
    pick: dict[str, Any],
    run: dict[str, Any],
    llm: LLM,
    data: AnalysisData,
    research: ai_data.Research,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """One row. A failure is recorded in ``error``; it never raises."""
    symbol = pick["symbol"]
    facts: dict[str, Any] = {}
    try:
        facts = ai_data.facts(pick, data, research, weights)
        answer = llm.complete_json(ai.PICK_SYSTEM, ai.prompt_for(facts))
        opinion = ai.parse_opinion(answer, facts)
    except (LLMError, ai.InvalidOpinion) as exc:
        return _row("pick", run, llm, symbol, pick_id=pick.get("id"), input=facts, error=str(exc))
    except Exception as exc:  # noqa: BLE001 - one pick failing must not stop the rest
        log.warning("ai_review.failed %s: %s", symbol, type(exc).__name__)
        return _row("pick", run, llm, symbol, pick_id=pick.get("id"), error="The review failed.")
    return _row(
        "pick",
        run,
        llm,
        symbol,
        pick_id=pick.get("id"),
        input=facts,
        output=opinion,
        verdict=opinion["verdict"],
    )


def review_each(
    picks: list[dict[str, Any]],
    run: dict[str, Any],
    llm: LLM,
    data: AnalysisData,
    research: ai_data.Research,
    pause: float,
    weights: dict[str, float] | None = None,
) -> Iterator[dict[str, Any]]:
    """One final row per pick. A failed pick is tried once more after all the others."""
    failed = []
    for position, pick in enumerate(picks):
        if position:
            time.sleep(pause)  # free-tier rate limit
        row = review_pick(pick, run, llm, data, research, weights)
        if row["error"]:
            failed.append(pick)
        else:
            yield row
    for pick in failed:
        time.sleep(pause)
        yield review_pick(pick, run, llm, data, research, weights)


_NOT_COMPARED = ("news_ids", "unverified_figures", "your_rules", "has_contract")


def compare(rows: list[dict[str, Any]], run: dict[str, Any], llm: LLM) -> dict[str, Any] | None:
    """A comparison of the successful reviews, or None with fewer than two."""
    reviews = [
        {
            "symbol": r["symbol"],
            "sector": r["input"]["pick"].get("sector"),
            "rank": position,
            **{k: v for k, v in r["output"].items() if k not in _NOT_COMPARED},
        }
        for position, r in enumerate(rows, start=1)
        if r["kind"] == "pick" and r["output"]
    ]
    if len(reviews) < 2:
        return None
    data = {"reviews": reviews}
    try:
        output = ai.parse_comparison(
            llm.complete_json(ai.COMPARE_SYSTEM, ai.prompt_for(data)), data
        )
    except (LLMError, ai.InvalidOpinion) as exc:
        return _row("compare", run, llm, "", input=data, error=str(exc))
    return _row("compare", run, llm, "", input=data, output=output)
