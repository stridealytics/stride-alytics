"""The alpha pipeline's ticker list (read-only for the app)."""

from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TickerInfo(Base):
    """The columns of ``ticker_universe`` the app reads."""

    __tablename__ = "ticker_universe"

    ticker: Mapped[str] = mapped_column(String, primary_key=True)
    company_name: Mapped[str | None] = mapped_column(String, nullable=True)
    sector: Mapped[str | None] = mapped_column(String, nullable=True)
