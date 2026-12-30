"""AI opinion on the top weekly or daily picks (``?list=daily``). Advisory: it changes no pick, rank, score or trade."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.ai import data as ai_data
from app.ai import repository as ai_repo
from app.ai import rules as ai
from app.ai import service as ai_review
from app.ai import trade
from app.ai.config import settings
from app.ai.llm import LLM, GeminiLLM
from app.api.deps import Ctx, get_ctx
from app.database import get_session
from app.domain.ev import rank_picks
from app.utils.logger import get_logger

log = get_logger(__name__)
router = APIRouter()

MANUAL_REVIEWS_PER_DAY = 30  # ticker reviews: three full runs, or fewer and some retries
# One run at a time. Held in memory: Render runs a single instance, and a restart ends the run.
_progress: dict[str, int] = {}


def get_llm() -> LLM | None:
    """None when no key is set, which switches the AI layer off."""
    if not settings.GEMINI_API_KEY:
        return None
    return GeminiLLM(settings.GEMINI_API_KEY, settings.AI_MODEL)


def get_research() -> tuple[Any, Any]:
    return ai_data.providers()


def is_daily(pick_list: Literal["weekly", "daily"] = Query("weekly", alias="list")) -> bool:
    return pick_list == "daily"


async def _listed_picks(ctx: Ctx, daily: bool) -> tuple[list[dict[str, Any]], str | None]:
    """The picks that have a contract, in the order their page shows them, with the week or day
    they belong to. A pick without one has no trade to judge."""
    if daily:
        picks, _, period = await ctx.repo.list_daily_picks()
    else:
        picks, period = await ctx.repo.list_picks(limit=50)
        picks = rank_picks(picks)
    return [p for p in picks if trade.has_contract(p)], period


async def _top_picks(ctx: Ctx, daily: bool) -> tuple[list[dict[str, Any]], str | None]:
    """The first ten of them: what is reviewed automatically and compared."""
    picks, period = await _listed_picks(ctx, daily)
    return picks[: ai.TOP_N], period


@router.get("/top-picks")
async def latest(
    ctx: Ctx = Depends(get_ctx),
    llm: LLM | None = Depends(get_llm),
    daily: bool = Depends(is_daily),
) -> dict[str, Any]:
    listed, week = await _listed_picks(ctx, daily)
    picks = listed[: ai.TOP_N]
    rows = await ai_repo.week_reviews(ctx.repo.s, date.fromisoformat(week), daily) if week else []
    best = ai_repo.best_per_symbol(rows)
    flagged = await ai_repo.flagged_symbols(ctx.repo.s, ctx.user_id)
    earlier = (
        await ai_repo.earlier_reviews(ctx.repo.s, date.fromisoformat(week))
        if daily and week
        else {}
    )
    top = [p["symbol"] for p in picks]
    reviews: list[dict[str, Any]] = []
    others: list[dict[str, Any]] = []  # asked for by hand, outside the ten
    unreviewed: list[str] = []
    current: set[str] = set()  # trades whose review is of today's contract
    for pick in listed:
        symbol = pick["symbol"]
        row = best.get(symbol)
        # A review made when the pick had no contract judged no trade, so it is not shown.
        if row and row.output and not trade.has_contract((row.input or {}).get("pick") or {}):
            row = None
        fresh = bool(row and row.output and trade.is_current(row.input, pick))
        if symbol in top:
            if fresh:
                current.add(symbol)
            else:
                unreviewed.append(symbol)
        if row:
            last = earlier.get(symbol)
            (reviews if symbol in top else others).append(
                {
                    "symbol": symbol,
                    "verdict": row.verdict,
                    "error": row.error,
                    "opinion": _opinion(row, symbol in flagged),
                    "news": row.input.get("news", []),
                    "outdated": bool(row.output) and not fresh,
                    "changes": (
                        ai.changes(last.output, row.output, last.pick_date.isoformat())
                        if last
                        else None
                    ),
                }
            )
    # The panel is about the ten, so a review outside them does not date it.
    rows = [r for r in rows if r.kind == "compare" or r.symbol in top]
    return {
        "success": True,
        "data": {
            "enabled": llm is not None,
            "running": bool(_progress),
            "done": _progress.get("done", 0),
            "total": _progress.get("total", 0),
            "week_of": week,
            "source": rows[-1].source if rows else None,
            "model": rows[-1].model if rows else None,
            "reviewed_at": rows[-1].created_at.isoformat() if rows else None,
            "reviews": reviews,
            "others": others,
            "top_symbols": top,
            "comparison": _comparison(rows, current),
            "unreviewed": unreviewed,
            "reviewable": len(picks),
        },
    }


def _comparison(rows: list[Any], current: set[str]) -> dict[str, Any] | None:
    """The newest comparison, unless a trade it compared has since left or changed."""
    row = next((r for r in reversed(rows) if r.kind == "compare" and r.output), None)
    if row is None:
        return None
    symbols = [r["symbol"] for r in (row.input or {}).get("reviews", [])]
    return {**row.output, "symbols": symbols} if set(symbols) <= current else None


def _opinion(row: Any, flagged: bool = False) -> dict[str, Any] | None:
    """The stored opinion, paused if a news flag has been set since it was made (BR-021)."""
    output: dict[str, Any] | None = row.output
    if not output or not flagged:
        return output
    reasons = [f"{row.symbol} has a news flag set."]
    paused = dict(output)
    if output.get("entry"):
        paused["entry"] = {"timing": "wait", "reason": " ".join(reasons)}
    rules = output.get("your_rules")
    if rules and not rules["paused"]:
        paused["your_rules"] = {**rules, "paused": True, "paused_reasons": reasons}
        paused["suggestion"] = ai.paused_suggestion(reasons)
    return paused


def _current_reviews(picks: list[dict[str, Any]], rows: list[Any]) -> dict[str, dict[str, Any]]:
    """By symbol, the good reviews made of the contract each pick has now."""
    best = ai_repo.best_per_symbol(rows)
    return {
        r.symbol: {"kind": "pick", "symbol": r.symbol, "input": r.input, "output": r.output}
        for p in picks
        if (r := best.get(p["symbol"])) is not None and r.output and trade.is_current(r.input, p)
    }


@router.post("/top-picks", status_code=202)
async def start(
    background: BackgroundTasks,
    ctx: Ctx = Depends(get_ctx),
    llm: LLM | None = Depends(get_llm),
    research: tuple[Any, Any] = Depends(get_research),
    daily: bool = Depends(is_daily),
) -> dict[str, Any]:
    if llm is None:
        raise HTTPException(503, "The AI layer is off: GEMINI_API_KEY is not set.")
    picks, week = await _top_picks(ctx, daily)
    if not picks:
        name = "daily" if daily else "weekly"
        raise HTTPException(409, f"No {name} pick has a contract to review.")
    good = _current_reviews(
        picks, await ai_repo.week_reviews(ctx.repo.s, date.fromisoformat(str(week)), daily)
    )
    # With some picks missing, review only those. Otherwise review everything afresh.
    todo = [p for p in picks if p["symbol"] not in good]
    kept = list(good.values())
    if not todo:
        todo, kept = picks, []
    return await _launch(ctx, background, picks, week, todo, kept, llm, research, daily)


@router.post("/top-picks/{symbol}", status_code=202)
async def start_one(
    symbol: str,
    background: BackgroundTasks,
    ctx: Ctx = Depends(get_ctx),
    llm: LLM | None = Depends(get_llm),
    research: tuple[Any, Any] = Depends(get_research),
    daily: bool = Depends(is_daily),
) -> dict[str, Any]:
    """Review one pick with a contract. One of the top ten is compared with the others again."""
    if llm is None:
        raise HTTPException(503, "The AI layer is off: GEMINI_API_KEY is not set.")
    listed, week = await _listed_picks(ctx, daily)
    pick = next((p for p in listed if p["symbol"] == symbol.upper()), None)
    if pick is None:
        raise HTTPException(404, "That ticker has no pick with a contract to review.")
    picks = listed[: ai.TOP_N]
    if pick not in picks:
        picks = [pick]  # on its own: nothing to compare
    others = [p for p in picks if p["symbol"] != pick["symbol"]]
    good = _current_reviews(
        others, await ai_repo.week_reviews(ctx.repo.s, date.fromisoformat(str(week)), daily)
    )
    kept = list(good.values())
    return await _launch(ctx, background, picks, week, [pick], kept, llm, research, daily)


async def _launch(
    ctx: Ctx,
    background: BackgroundTasks,
    picks: list[dict[str, Any]],
    week: str | None,
    todo: list[dict[str, Any]],
    kept: list[dict[str, Any]],
    llm: LLM,
    research: tuple[Any, Any],
    daily: bool,
) -> dict[str, Any]:
    weights = await ai_repo.regime_weights(ctx.repo.s, ctx.user_id)
    flagged = await ai_repo.flagged_symbols(ctx.repo.s, ctx.user_id)
    used = await ai_repo.manual_reviews_today(ctx.repo.s)
    if used >= MANUAL_REVIEWS_PER_DAY:
        raise HTTPException(
            429, f"The limit of {MANUAL_REVIEWS_PER_DAY} ticker reviews a day is reached."
        )
    # Nothing is awaited between this check and the claim, so two requests cannot both pass.
    if _progress:
        raise HTTPException(409, "A review is already running.")
    _progress.update(done=0, total=len(todo))
    run = {"run_id": str(uuid.uuid4()), "source": "manual", "week_of": week}
    order = [p["symbol"] for p in picks]
    background.add_task(_run, todo, kept, order, run, llm, research, weights, flagged, daily)
    return {"success": True, "data": {"total": len(todo)}}


async def _save(row: dict[str, Any], daily: bool) -> None:
    async with get_session() as session:
        await ai_repo.add_review(session, row, daily)


async def _run(
    todo: list[dict[str, Any]],
    kept: list[dict[str, Any]],
    order: list[str],
    run: dict[str, Any],
    llm: LLM,
    research: tuple[Any, Any],
    weights: dict[str, float] | None,
    flagged: set[str],
    daily: bool,
) -> None:
    rows: list[dict[str, Any]] = []
    try:
        reviews = ai_review.review_each(
            todo,
            run,
            llm,
            *research,
            pause=settings.AI_PAUSE_SECONDS,
            weights=weights,
            flagged=flagged,
        )
        while row := await asyncio.to_thread(next, reviews, None):
            await _save(row, daily)
            rows.append(row)
            _progress["done"] = len(rows)
        # A new comparison only when something new succeeded and the limit allows one.
        if any(r["output"] for r in rows) and not ai_review.out_of_quota(rows):
            everything = sorted(kept + rows, key=lambda r: order.index(r["symbol"]))
            comparison = await asyncio.to_thread(ai_review.compare, everything, run, llm)
            if comparison:
                await _save(comparison, daily)
    except Exception as exc:  # noqa: BLE001 - a background task has no caller to tell
        log.warning("ai.run_failed", error=type(exc).__name__)
    finally:
        _progress.clear()
