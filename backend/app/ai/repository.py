"""Reads and writes ``ai_reviews`` only."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.model import AiReview


async def add_review(session: AsyncSession, row: dict[str, Any]) -> None:
    values = dict(row)
    values["run_id"] = UUID(str(values["run_id"]))
    values["pick_id"] = UUID(values["pick_id"]) if values["pick_id"] else None
    values["week_of"] = date.fromisoformat(str(values["week_of"]))
    values["created_at"] = datetime.fromisoformat(values["created_at"])
    session.add(AiReview(**values))
    await session.commit()


async def latest_run(session: AsyncSession, week_of: date) -> list[AiReview]:
    """Every row of the newest run for ``week_of``."""
    run_id = await session.scalar(
        select(AiReview.run_id)
        .where(AiReview.week_of == week_of)
        .order_by(AiReview.created_at.desc())
        .limit(1)
    )
    if run_id is None:
        return []
    rows = await session.scalars(
        select(AiReview).where(AiReview.run_id == run_id).order_by(AiReview.created_at)
    )
    return list(rows.all())


async def manual_runs_today(session: AsyncSession) -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    count = await session.scalar(
        select(func.count(func.distinct(AiReview.run_id))).where(
            AiReview.source == "manual", AiReview.created_at >= start
        )
    )
    return int(count or 0)
