"""ORM model for daily at-the-money implied volatility (migration 018)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import DECIMAL, TIMESTAMP, Date, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models._types import utcnow


class IvHistory(Base):
    __tablename__ = "iv_history"

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    atm_iv: Mapped[float] = mapped_column(DECIMAL(6, 4), nullable=False)
    dte: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=utcnow, server_default=text("now()"), nullable=False
    )
