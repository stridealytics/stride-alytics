"""Reads and writes ``ai_reviews`` and ``daily_ai_reviews``. The other queries only read the regime weights and news flags."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model import AiReview, DailyAiReview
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


async def add_review(session: AsyncSession, row: dict[str, Any], daily: bool = False) -> None:
    values = dict(row)
    values["run_id"] = UUID(str(values["run_id"]))
    values["pick_id"] = UUID(values["pick_id"]) if values["pick_id"] else None
    day = date.fromisoformat(str(values.pop("week_of")))
    values["pick_date" if daily else "week_of"] = day
    values["created_at"] = datetime.fromisoformat(values["created_at"])
    session.add((DailyAiReview if daily else AiReview)(**values))
    await session.commit()


async def week_reviews(session: AsyncSession, period: date, daily: bool = False) -> list[Any]:
    """Every row for the week (or the day, for the daily list), oldest first."""
    model: Any = DailyAiReview if daily else AiReview
    column = model.pick_date if daily else model.week_of
    rows = await session.scalars(select(model).where(column == period).order_by(model.created_at))
    return list(rows.all())


async def earlier_reviews(session: AsyncSession, day: date) -> dict[str, DailyAiReview]:
    """Each ticker's newest successful daily review from before ``day``, within two weeks."""
    rows = await session.scalars(
        select(DailyAiReview)
        .where(
            DailyAiReview.kind == "pick",
            DailyAiReview.output.is_not(None),
            DailyAiReview.pick_date < day,
            DailyAiReview.pick_date >= day - timedelta(days=14),
        )
        .order_by(DailyAiReview.pick_date, DailyAiReview.created_at)
    )
    return {row.symbol: row for row in rows.all()}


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
    """Ticker reviews asked for by hand today on both lists, which share one free quota
    (comparisons are not counted)."""
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    total = 0
    for model in (AiReview, DailyAiReview):
        total += (
            await session.scalar(
                select(func.count()).where(
                    model.source == "manual", model.kind == "pick", model.created_at >= start
                )
            )
            or 0
        )
    return int(total)
