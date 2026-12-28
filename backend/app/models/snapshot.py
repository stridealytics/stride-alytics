"""ORM model for saved option chains (migration 024), written by the scheduler."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import DECIMAL, Date, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._types import JSONType


class OptionSnapshot(Base):
    """The last chain saved for one ticker and expiry (read-only for the app)."""

    __tablename__ = "option_snapshots"

    symbol: Mapped[str] = mapped_column(Text, primary_key=True)
    expiry: Mapped[date] = mapped_column(Date, primary_key=True)
    spot: Mapped[float] = mapped_column(DECIMAL(12, 4), nullable=False)
    contracts: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
