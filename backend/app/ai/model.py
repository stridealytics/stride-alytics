"""ORM models for AI opinions (migrations 025 and 028). The AI layer's only tables."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, Date, DateTime, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._types import JSONType, new_uuid

# None is stored as SQL NULL, not as the JSON value null, so ``output IS NULL`` means no answer.
_OPTIONAL_JSON = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class ReviewColumns:
    """One opinion: on a pick, or comparing a run's picks. Never updated."""

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=new_uuid, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[UUID] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)  # pick | compare
    source: Mapped[str] = mapped_column(String(8), nullable=False)  # auto | manual
    symbol: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # No foreign key: the picks are pruned and the opinion is kept.
    pick_id: Mapped[UUID | None] = mapped_column(nullable=True)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[int] = mapped_column(Integer, nullable=False)
    input: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    output: Mapped[dict[str, Any] | None] = mapped_column(_OPTIONAL_JSON, nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(8), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AiReview(ReviewColumns, Base):
    """An opinion on a weekly pick."""

    __tablename__ = "ai_reviews"

    week_of: Mapped[date] = mapped_column(Date, nullable=False)


class DailyAiReview(ReviewColumns, Base):
    """An opinion on a daily pick."""

    __tablename__ = "daily_ai_reviews"

    pick_date: Mapped[date] = mapped_column(Date, nullable=False)
