"""ORM model for paper trades (migration 023), written by scheduler/scripts/paper_track.py."""

from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import DECIMAL, Boolean, Date, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._types import JSONType, new_uuid


class PaperTrade(Base):
    """One simulated trade (read-only for the app)."""

    __tablename__ = "paper_trades"

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=new_uuid, server_default=text("gen_random_uuid()")
    )
    source_date: Mapped[date] = mapped_column(Date, nullable=False)
    week_of: Mapped[date] = mapped_column(Date, nullable=False)
    underlying_price: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    fee: Mapped[float] = mapped_column(DECIMAL(6, 2), nullable=False)
    symbol: Mapped[str] = mapped_column(Text, nullable=False)
    strategy: Mapped[str] = mapped_column(Text, nullable=False)
    variant: Mapped[str] = mapped_column(Text, nullable=False, default="")
    published: Mapped[bool] = mapped_column(Boolean, nullable=False)
    expiry: Mapped[date] = mapped_column(Date, nullable=False)
    legs: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    opened_on: Mapped[date] = mapped_column(Date, nullable=False)
    open_cash: Mapped[float] = mapped_column(DECIMAL(10, 4), nullable=False)
    open_mid: Mapped[float] = mapped_column(DECIMAL(10, 4), nullable=False)
    max_loss: Mapped[float] = mapped_column(DECIMAL(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    closed_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    close_cash: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    realized_pnl: Mapped[float | None] = mapped_column(DECIMAL(12, 2), nullable=True)


class PaperMark(Base):
    """A trade's value on one day; ``close_cash`` is null when a quote was missing."""

    __tablename__ = "paper_marks"

    trade_id: Mapped[UUID] = mapped_column(ForeignKey("paper_trades.id"), primary_key=True)
    as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    close_cash: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    close_mid: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockClose(Base):
    """A recommended symbol's share close on one day."""

    __tablename__ = "stock_closes"

    symbol: Mapped[str] = mapped_column(Text, primary_key=True)
    as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    close: Mapped[float] = mapped_column(DECIMAL(12, 4), nullable=False)
    split_ratio: Mapped[float | None] = mapped_column(DECIMAL(10, 4), nullable=True)
