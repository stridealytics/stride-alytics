"""Review picks one at a time, then compare them. Shared by the backend and the scheduler.

Returns rows for the ``ai_reviews`` table and writes nothing else.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Collection, Iterator
from datetime import datetime, timezone
from typing import Any

from app.ai import data as ai_data
from app.ai import rules as ai
from app.ai.llm import LLM, QUOTA_MESSAGE, LLMError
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
    flagged: Collection[str] = (),
) -> dict[str, Any]:
    """One row. A failure is recorded in ``error``; it never raises."""
    symbol = pick["symbol"]
    facts: dict[str, Any] = {}
    try:
        facts = ai_data.facts(pick, data, research, weights, flagged)
        schema = ai.pick_schema(facts["allowed_strategies"])
        answer = llm.complete_json(ai.PICK_SYSTEM, ai.prompt_for(facts), schema)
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


def out_of_quota(rows: list[dict[str, Any]]) -> bool:
    return any(r["error"] == QUOTA_MESSAGE for r in rows)


def review_each(
    picks: list[dict[str, Any]],
    run: dict[str, Any],
    llm: LLM,
    data: AnalysisData,
    research: ai_data.Research,
    pause: float,
    weights: dict[str, float] | None = None,
    flagged: Collection[str] = (),
) -> Iterator[dict[str, Any]]:
    """One final row per pick asked about. A failed pick is tried once more after all the others.

    A used-up free limit ends the run: the picks not yet asked about get no row.
    """
    failed: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for position, pick in enumerate(picks):
        if position:
            time.sleep(pause)  # free-tier rate limit
        row = review_pick(pick, run, llm, data, research, weights, flagged)
        if out_of_quota([row]):
            yield from (earlier for _, earlier in failed)
            yield row
            return
        if row["error"]:
            failed.append((pick, row))
        else:
            yield row
    for position, (pick, _) in enumerate(failed):
        time.sleep(pause)
        row = review_pick(pick, run, llm, data, research, weights, flagged)
        yield row
        if out_of_quota([row]):
            yield from (earlier for _, earlier in failed[position + 1 :])
            return


_NOT_COMPARED = ("news_ids", "unverified_figures", "your_rules", "has_contract")
# What the comparison needs to know about each trade.
_COMPARED_PICK = ("sector", "side", "expiry", "delta", "rationale")


def _compared(row: dict[str, Any]) -> dict[str, Any]:
    facts = row["input"]
    pick = facts.get("pick") or {}
    return {
        "symbol": row["symbol"],
        **{k: pick.get(k) for k in _COMPARED_PICK},
        "trade_numbers": facts.get("trade_numbers"),
        "next_earnings": (facts.get("events") or {}).get("next_earnings"),
        **{k: v for k, v in row["output"].items() if k not in _NOT_COMPARED},
    }


def compare(rows: list[dict[str, Any]], run: dict[str, Any], llm: LLM) -> dict[str, Any] | None:
    """A comparison of the successful reviews, or None with fewer than two.

    ``rows`` are in the order of the picks.
    """
    reviews = [
        {**_compared(r), "rank": position}
        for position, r in enumerate(rows, start=1)
        if r["kind"] == "pick" and r["output"]
    ]
    if len(reviews) < 2:
        return None
    data = {"reviews": reviews}
    try:
        output = ai.parse_comparison(
            llm.complete_json(ai.COMPARE_SYSTEM, ai.prompt_for(data), ai.COMPARE_SCHEMA), data
        )
    except (LLMError, ai.InvalidOpinion) as exc:
        return _row("compare", run, llm, "", input=data, error=str(exc))
    return _row("compare", run, llm, "", input=data, output=output)
