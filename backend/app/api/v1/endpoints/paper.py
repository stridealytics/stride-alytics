"""Results of the paper-tracked screener contracts (BR-121). Read-only."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import Ctx, get_ctx
from app.domain import history, paper

router = APIRouter()


PickList = Literal["weekly", "daily"]


@router.get("/report")
async def report(
    pick_list: PickList = Query(default="weekly", alias="list"), ctx: Ctx = Depends(get_ctx)
) -> dict[str, Any]:
    """Results per strategy. Empty until the paper tracking job has run. The daily list also has
    its results by score, New or Repeat, and Wait."""
    daily = pick_list == "daily"
    trades = await ctx.repo.list_paper_trades(daily)
    return {
        "success": True,
        "data": paper.summarize(trades),
        "minimum_trades": paper.MIN_CLOSED_TRADES,
        "breakdown": paper.breakdown(trades) if daily else [],
    }


@router.get("/history")
async def recommendation_history(
    limit: int = Query(default=200, ge=1, le=200),
    pick_list: PickList = Query(default="weekly", alias="list"),
    days: int = Query(default=30, ge=1, le=365, description="Daily list only"),
    ctx: Ctx = Depends(get_ctx),
) -> dict[str, Any]:
    """Past recommendations, newest first, with their paper results. The weekly list returns the
    last ``limit`` rows; the daily list one row per recommendation over the last ``days`` days."""
    if pick_list == "daily":
        picks, trades, marks, closes = await ctx.repo.history_inputs(None, daily=True)
        since = date.today() - timedelta(days=days)
        rows = history.build_daily(picks, trades, marks, closes, date.today(), since)
    else:
        picks, trades, marks, closes = await ctx.repo.history_inputs(limit)
        rows = history.build(picks, trades, marks, closes, date.today(), limit)
    return {"success": True, "data": rows}
