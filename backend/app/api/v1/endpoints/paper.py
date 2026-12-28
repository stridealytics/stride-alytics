"""Results of the paper-tracked screener contracts (BR-121). Read-only."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import Ctx, get_ctx
from app.domain import history, paper

router = APIRouter()


@router.get("/report")
async def report(ctx: Ctx = Depends(get_ctx)) -> dict[str, Any]:
    """Results per strategy. Empty until the paper tracking job has run."""
    trades = await ctx.repo.list_paper_trades()
    return {
        "success": True,
        "data": paper.summarize(trades),
        "minimum_trades": paper.MIN_CLOSED_TRADES,
    }


@router.get("/history")
async def recommendation_history(
    limit: int = Query(default=200, ge=1, le=200), ctx: Ctx = Depends(get_ctx)
) -> dict[str, Any]:
    """Past recommendations, newest first, with their paper results."""
    picks, trades, marks, closes = await ctx.repo.history_inputs(limit)
    rows = history.build(picks, trades, marks, closes, date.today(), limit)
    return {"success": True, "data": rows}
