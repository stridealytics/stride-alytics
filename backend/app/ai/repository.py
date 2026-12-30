"""Reads and writes ``ai_reviews``. The other queries only read the regime weights and news flags."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model import AiReview
from app.models import SymbolFlag, UserSettings


async def regime_weights(session: AsyncSession, user_id: UUID) -> dict[str, float] | None:
    """The weights from Settings, or None for the defaults. Never creates the settings row."""
    return await session.scalar(
        select(UserSettings.regime_weights).where(UserSettings.user_id == user_id)
    )


async def flagged_symbols(session: AsyncSession, user_id: UUID) -> set[str]:
    """The tickers with a news flag set, which pauses new trades (BR-021)."""
    rows = await session.scalars(
        select(SymbolFlag.symbol).where(SymbolFlag.user_id == user_id, SymbolFlag.news_flag)
    )
    return set(rows.all())


async def add_review(session: AsyncSession, row: dict[str, Any]) -> None:
    values = dict(row)
    values["run_id"] = UUID(str(values["run_id"]))
    values["pick_id"] = UUID(values["pick_id"]) if values["pick_id"] else None
    values["week_of"] = date.fromisoformat(str(values["week_of"]))
    values["created_at"] = datetime.fromisoformat(values["created_at"])
    session.add(AiReview(**values))
    await session.commit()


async def week_reviews(session: AsyncSession, week_of: date) -> list[AiReview]:
    """Every row for ``week_of``, oldest first."""
    rows = await session.scalars(
        select(AiReview).where(AiReview.week_of == week_of).order_by(AiReview.created_at)
    )
    return list(rows.all())


def best_per_symbol(rows: list[AiReview]) -> dict[str, AiReview]:
    """Each ticker's newest successful review, or its newest failure if it has none."""
    best: dict[str, AiReview] = {}
    for row in rows:
        if row.kind == "pick" and (
            row.output or not (row.symbol in best and best[row.symbol].output)
        ):
            best[row.symbol] = row
    return best


async def manual_reviews_today(session: AsyncSession) -> int:
    """Ticker reviews asked for by hand today (comparisons are not counted)."""
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    count = await session.scalar(
        select(func.count()).where(
            AiReview.source == "manual", AiReview.kind == "pick", AiReview.created_at >= start
        )
    )
    return int(count or 0)
