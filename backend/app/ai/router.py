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

MANUAL_RUNS_PER_DAY = 3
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
    rows = await ai_repo.latest_run(ctx.repo.s, date.fromisoformat(week)) if week else []
    reviewed = {r.symbol for r in rows if r.kind == "pick" and r.output}
    comparison = next((r.output for r in rows if r.kind == "compare"), None)
    return {
        "success": True,
        "data": {
            "enabled": llm is not None,
            "running": bool(_progress),
            "done": _progress.get("done", 0),
            "total": _progress.get("total", 0),
            "week_of": week,
            "source": rows[0].source if rows else None,
            "model": rows[0].model if rows else None,
            "reviewed_at": rows[-1].created_at.isoformat() if rows else None,
            "reviews": [
                {
                    "symbol": r.symbol,
                    "verdict": r.verdict,
                    "error": r.error,
                    "opinion": r.output,
                    "news": r.input.get("news", []),
                }
                for r in rows
                if r.kind == "pick"
            ],
            "comparison": comparison,
            "unreviewed": [p["symbol"] for p in picks if p["symbol"] not in reviewed],
        },
    }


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
    if await ai_repo.manual_runs_today(ctx.repo.s) >= MANUAL_RUNS_PER_DAY:
        raise HTTPException(429, f"The limit of {MANUAL_RUNS_PER_DAY} reviews a day is reached.")
    if _progress:
        raise HTTPException(409, "A review is already running.")
    _progress.update(done=0, total=len(picks))
    run = {"run_id": str(uuid.uuid4()), "source": "manual", "week_of": week}
    background.add_task(_run, picks, run, llm, research)
    return {"success": True, "data": {"total": len(picks)}}


async def _save(row: dict[str, Any]) -> None:
    async with get_session() as session:
        await ai_repo.add_review(session, row)


async def _run(
    picks: list[dict[str, Any]], run: dict[str, Any], llm: LLM, research: tuple[Any, Any]
) -> None:
    rows: list[dict[str, Any]] = []
    try:
        for position, pick in enumerate(picks):
            if position:
                await asyncio.sleep(settings.AI_PAUSE_SECONDS)  # free-tier rate limit
            row = await asyncio.to_thread(ai_review.review_pick, pick, run, llm, *research)
            await _save(row)
            rows.append(row)
            _progress["done"] = position + 1
        comparison = await asyncio.to_thread(ai_review.compare, rows, run, llm)
        if comparison:
            await _save(comparison)
    except Exception as exc:  # noqa: BLE001 - a background task has no caller to tell
        log.warning("ai.run_failed", error=type(exc).__name__)
    finally:
        _progress.clear()
