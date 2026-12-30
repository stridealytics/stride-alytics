"""Review picks one at a time, then compare them. Shared by the backend and the scheduler.

Returns rows for the ``ai_reviews`` table and writes nothing else.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Collection, Iterator, Mapping
from datetime import date, datetime, timezone
from typing import Any

from app.ai import data as ai_data
from app.ai import rules as ai
from app.ai import trade
from app.ai.llm import LLM, QUOTA_MESSAGE, LLMError
from app.services.analysis_data import AnalysisData

log = logging.getLogger(__name__)

# How long, and through how big a price move, a daily review may stand in for a new one.
REUSE_DAYS = 3
REUSE_PRICE_PCT = 2.0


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


def _price(facts: dict[str, Any]) -> float | None:
    return (facts.get("technicals") or {}).get("price")


def _earnings(facts: dict[str, Any]) -> str | None:
    return (facts.get("events") or {}).get("next_earnings")


def _reuse(
    previous: dict[str, Any], pick: dict[str, Any], facts: dict[str, Any], day: str
) -> dict[str, Any] | None:
    """The earlier opinion, when nothing has happened that a new one should weigh; else None.

    Today's headlines are not compared, so ``REUSE_DAYS`` bounds how long one is missed.
    """
    then, output = previous["input"], previous["output"]
    signals = facts.get("today_signals") or {}
    since = output.get("carried_from") or str(previous["pick_date"])[:10]
    old, new = _price(then), _price(facts)
    if (
        previous["prompt_version"] != ai.PROMPT_VERSION
        or not trade.is_current(then, pick)
        or (date.fromisoformat(day) - date.fromisoformat(since)).days > REUSE_DAYS
        or signals.get("wait_reason")
        or (then.get("today_signals") or {}).get("wait_reason")
        or not old
        or not new
        or abs(new / old - 1) * 100 > REUSE_PRICE_PCT
        or facts["allowed_strategies"] != then.get("allowed_strategies")
        or _earnings(facts) != _earnings(then)
    ):
        return None
    rules = facts["your_rules"]  # today's, worked out by the formulas
    opinion = {**output, "your_rules": rules, "carried_from": since}
    if rules and rules["paused"]:
        opinion["suggestion"] = ai.paused_suggestion(rules["paused_reasons"])
    opinion["entry"] = ai.entry_advice(output.get("entry"), opinion["verdict"], rules, None)
    return opinion


def review_pick(
    pick: dict[str, Any],
    run: dict[str, Any],
    llm: LLM,
    data: AnalysisData,
    research: ai_data.Research,
    weights: dict[str, float] | None = None,
    flagged: Collection[str] = (),
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One row. A failure is recorded in ``error``; it never raises.

    ``previous`` is the ticker's last daily review, which is copied without asking the model when
    nothing has changed. The copy keeps the facts the model was given.
    """
    symbol = pick["symbol"]
    facts: dict[str, Any] = {}
    try:
        facts = ai_data.facts(pick, data, research, weights, flagged)
        carried = _reuse(previous, pick, facts, str(run["week_of"])) if previous else None
        if previous and carried:
            return _row(
                "pick",
                run,
                llm,
                symbol,
                pick_id=pick.get("id"),
                model=previous["model"],
                input=previous["input"],
                output=carried,
                verdict=carried["verdict"],
            )
        daily = "today_signals" in facts
        schema = ai.pick_schema(facts["allowed_strategies"], daily)
        system = ai.DAILY_SYSTEM if daily else ai.PICK_SYSTEM
        answer = llm.complete_json(system, ai.prompt_for(facts), schema)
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
    previous: Mapping[str, dict[str, Any]] | None = None,
) -> Iterator[dict[str, Any]]:
    """One final row per pick asked about. A failed pick is tried once more after all the others.

    A used-up free limit ends the run: the picks not yet asked about get no row.
    """
    failed: list[tuple[dict[str, Any], dict[str, Any]]] = []
    previous = previous or {}
    for position, pick in enumerate(picks):
        if position:
            time.sleep(pause)  # free-tier rate limit
        last = previous.get(pick["symbol"])
        row = review_pick(pick, run, llm, data, research, weights, flagged, last)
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
        last = previous.get(pick["symbol"])
        row = review_pick(pick, run, llm, data, research, weights, flagged, last)
        yield row
        if out_of_quota([row]):
            yield from (earlier for _, earlier in failed[position + 1 :])
            return


_NOT_COMPARED = ("news_ids", "unverified_figures", "your_rules", "has_contract", "carried_from")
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


def _judged(symbol: str, opinion: dict[str, Any]) -> tuple[Any, ...]:
    return (symbol, opinion.get("verdict"), opinion.get("score"), opinion.get("summary"))


def carried_comparison(
    previous: dict[str, Any] | None,
    rows: list[dict[str, Any]],
    run: dict[str, Any],
    llm: LLM,
) -> dict[str, Any] | None:
    """A copy of an earlier comparison, when every review is a copy and it compared the same ones."""
    reviews = [r for r in rows if r["kind"] == "pick" and r["output"]]
    if not previous or len(reviews) < 2:
        return None
    if not all(r["output"].get("carried_from") for r in reviews):
        return None
    compared = {_judged(r["symbol"], r) for r in previous["input"].get("reviews", [])}
    if compared != {_judged(r["symbol"], r["output"]) for r in reviews}:
        return None
    return _row(
        "compare",
        run,
        llm,
        "",
        model=previous["model"],
        input=previous["input"],
        output=previous["output"],
    )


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
