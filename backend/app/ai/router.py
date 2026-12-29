"""AI opinion on the top weekly picks. Advisory: it changes no pick, rank, score or trade."""

from __future__ import annotations

import asyncio
import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.ai import data as ai_data
from app.ai import repository as ai_repo
from app.ai import rules as ai
from app.ai import service as ai_review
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


async def _top_picks(ctx: Ctx) -> tuple[list[dict[str, Any]], str | None]:
    """The first ten, in the order the Weekly Picks page shows them."""
    picks, week = await ctx.repo.list_picks(limit=50)
    return rank_picks(picks)[: ai.TOP_N], week


@router.get("/top-picks")
async def latest(ctx: Ctx = Depends(get_ctx), llm: LLM | None = Depends(get_llm)) -> dict[str, Any]:
    picks, week = await _top_picks(ctx)
    rows = await ai_repo.week_reviews(ctx.repo.s, date.fromisoformat(week)) if week else []
    best = ai_repo.best_per_symbol(rows)
    shown = [best[p["symbol"]] for p in picks if p["symbol"] in best]
    comparison = next((r.output for r in reversed(rows) if r.kind == "compare" and r.output), None)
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
            "reviews": [
                {
                    "symbol": r.symbol,
                    "verdict": r.verdict,
                    "error": r.error,
                    "opinion": _opinion(r),
                    "news": r.input.get("news", []),
                }
                for r in shown
            ],
            "comparison": comparison,
            "unreviewed": [
                p["symbol"]
                for p in picks
                if p["symbol"] not in best or not best[p["symbol"]].output
            ],
        },
    }


def _opinion(row: Any) -> dict[str, Any] | None:
    """The stored opinion. Older ones get ``has_contract`` from the pick they were made from."""
    output: dict[str, Any] | None = row.output
    pick = (row.input or {}).get("pick")
    if not output or "has_contract" in output or pick is None:
        return output
    return {**output, "has_contract": ai.has_contract(pick)}


@router.post("/top-picks", status_code=202)
async def start(
    background: BackgroundTasks,
    ctx: Ctx = Depends(get_ctx),
    llm: LLM | None = Depends(get_llm),
    research: tuple[Any, Any] = Depends(get_research),
) -> dict[str, Any]:
    if llm is None:
        raise HTTPException(503, "The AI layer is off: GEMINI_API_KEY is not set.")
    picks, week = await _top_picks(ctx)
    if not picks:
        raise HTTPException(409, "There are no weekly picks to review.")
    await _check_can_run(ctx)
    rows = await ai_repo.week_reviews(ctx.repo.s, date.fromisoformat(str(week)))
    good = {s: r for s, r in ai_repo.best_per_symbol(rows).items() if r.output}
    kept = [
        {"kind": "pick", "symbol": r.symbol, "input": r.input, "output": r.output}
        for p in picks
        if (r := good.get(p["symbol"])) is not None
    ]
    # With some picks missing, review only those. Otherwise review everything afresh.
    todo = [p for p in picks if p["symbol"] not in good]
    if not todo:
        todo, kept = picks, []
    _progress.update(done=0, total=len(todo))
    run = {"run_id": str(uuid.uuid4()), "source": "manual", "week_of": week}
    order = [p["symbol"] for p in picks]
    background.add_task(
        _run,
        todo,
        kept,
        order,
        run,
        llm,
        research,
        await ai_repo.regime_weights(ctx.repo.s, ctx.user_id),
    )
    return {"success": True, "data": {"total": len(todo)}}


@router.post("/top-picks/{symbol}", status_code=202)
async def start_one(
    symbol: str,
    background: BackgroundTasks,
    ctx: Ctx = Depends(get_ctx),
    llm: LLM | None = Depends(get_llm),
    research: tuple[Any, Any] = Depends(get_research),
) -> dict[str, Any]:
    """Review one of the top ten, for example after it failed. The comparison is left as it is."""
    if llm is None:
        raise HTTPException(503, "The AI layer is off: GEMINI_API_KEY is not set.")
    picks, week = await _top_picks(ctx)
    pick = next((p for p in picks if p["symbol"] == symbol.upper()), None)
    if pick is None:
        raise HTTPException(404, "That ticker is not one of the top ten picks.")
    await _check_can_run(ctx)
    _progress.update(done=0, total=1)
    run = {"run_id": str(uuid.uuid4()), "source": "manual", "week_of": week}
    background.add_task(
        _run,
        [pick],
        [],
        None,
        run,
        llm,
        research,
        await ai_repo.regime_weights(ctx.repo.s, ctx.user_id),
    )
    return {"success": True, "data": {"total": 1}}


async def _check_can_run(ctx: Ctx) -> None:
    if await ai_repo.manual_reviews_today(ctx.repo.s) >= MANUAL_REVIEWS_PER_DAY:
        raise HTTPException(
            429, f"The limit of {MANUAL_REVIEWS_PER_DAY} ticker reviews a day is reached."
        )
    if _progress:
        raise HTTPException(409, "A review is already running.")


async def _save(row: dict[str, Any]) -> None:
    async with get_session() as session:
        await ai_repo.add_review(session, row)


async def _run(
    todo: list[dict[str, Any]],
    kept: list[dict[str, Any]],
    order: list[str] | None,  # None: do not compare
    run: dict[str, Any],
    llm: LLM,
    research: tuple[Any, Any],
    weights: dict[str, float] | None,
) -> None:
    rows: list[dict[str, Any]] = []
    try:
        reviews = ai_review.review_each(
            todo, run, llm, *research, pause=settings.AI_PAUSE_SECONDS, weights=weights
        )
        while row := await asyncio.to_thread(next, reviews, None):
            await _save(row)
            rows.append(row)
            _progress["done"] = len(rows)
        # A new comparison only when something new succeeded.
        if order and any(r["output"] for r in rows):
            everything = sorted(kept + rows, key=lambda r: order.index(r["symbol"]))
            comparison = await asyncio.to_thread(ai_review.compare, everything, run, llm)
            if comparison:
                await _save(comparison)
    except Exception as exc:  # noqa: BLE001 - a background task has no caller to tell
        log.warning("ai.run_failed", error=type(exc).__name__)
    finally:
        _progress.clear()
