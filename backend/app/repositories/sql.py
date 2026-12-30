"""SQLAlchemy repository (PostgreSQL in production, SQLite in dev/tests).

Conventions
-----------
* Every method is scoped to ``user_id``; another user's rows behave as "not found".
* ``KeyError`` = not found, ``ValueError`` = rule violation (duplicate, already closed, ...).
  Endpoints translate these to 404 / 409 / 422.
* Public write methods commit. Audit rows are written in the *same* transaction as the
  change they describe, so a change can never exist without its audit record.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app import models as m
from app.domain.downtrend import pick_text
from app.domain.regime_score import RegimeScore
from app.domain.thresholds import resolve as resolve_thresholds
from app.services.portfolio import Portfolio, Trade, calculate_pnl

logger = structlog.get_logger(__name__)


class InvalidInputError(ValueError):
    """The request is well-formed but not acceptable (endpoints map it to 422)."""


_TRADE_SORTS = {"entry_date", "symbol", "created_at"}
SETTINGS_FIELDS = (
    "notify_weekly_picks",
    "notify_market_regime",
    "default_symbol",
    "theme",
    "screener_preset",
    "account_size",
    "base_risk_pct",
    "growth_risk_pct",
    "min_equity",
    "band_caps",
    "regime_weights",
    "widget_toggles",
    "enforce_gate",
    "thresholds",
)


# ---------- helpers ----------


def _num(value: Decimal | float | None) -> float | None:
    return None if value is None else float(value)


def _iso(dt: datetime | None) -> str | None:
    """ISO-8601 in UTC. SQLite returns naive datetimes; they are always UTC here."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _as_dt(d: date | None) -> datetime | None:
    return None if d is None else datetime.combine(d, time.min, tzinfo=timezone.utc)


def _as_date(dt: datetime | date | None) -> date | None:
    if dt is None:
        return None
    return dt.date() if isinstance(dt, datetime) else dt


def _to_trade(row: m.Trade) -> Trade:
    return Trade(
        id=row.id,
        user_id=row.user_id,
        portfolio_id=row.portfolio_id,
        symbol=row.symbol,
        trade_type=row.trade_type,
        direction=row.direction,
        entry_price=float(row.entry_price),
        exit_price=_num(row.exit_price),
        quantity=row.quantity,
        entry_date=_as_date(row.entry_date),
        exit_date=_as_date(row.exit_date),
        notes=row.notes,
        strike=_num(row.strike),
        expiry=_as_date(row.expiry),
        strategy=row.strategy,
        layer=row.layer,
        band=row.band,
        risk_amount=_num(row.risk_amount),
        credit=_num(row.credit),
        entry_ev=_num(row.entry_ev),
        long_strike=_num(row.long_strike),
    )


def _to_portfolio(row: m.Portfolio, trades: list[m.Trade] | None = None) -> Portfolio:
    return Portfolio(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        description=row.description,
        trades=[_to_trade(t) for t in (trades if trades is not None else [])],
    )


def trade_snapshot(t: Trade) -> dict[str, Any]:
    """JSON-safe description of a trade for audit rows."""
    return {
        "symbol": t.symbol,
        "trade_type": t.trade_type,
        "direction": t.direction,
        "quantity": t.quantity,
        "entry_price": t.entry_price,
        "exit_price": t.exit_price,
        "entry_date": t.entry_date.isoformat() if t.entry_date else None,
        "exit_date": t.exit_date.isoformat() if t.exit_date else None,
        "strike": t.strike,
        "long_strike": t.long_strike,
        "expiry": t.expiry.isoformat() if t.expiry else None,
        "strategy": t.strategy,
        "layer": t.layer,
        "band": t.band,
        "risk_amount": t.risk_amount,
        "credit": t.credit,
        "entry_ev": t.entry_ev,
        "notes": t.notes,
    }


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


class Repo:
    """All persistence for one request (one ``AsyncSession``)."""

    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ------------------------------------------------------------------ users

    async def ensure_user(self, user_id: UUID, email: str | None) -> None:
        """Create the ``public.users`` row on first sight (Supabase signup does not)."""
        if await self.s.get(m.User, user_id) is not None:
            return
        address = email or f"{user_id}@local.invalid"
        self.s.add(m.User(id=user_id, email=address))
        try:
            await self.s.commit()
        except IntegrityError:
            await self.s.rollback()
            if await self.s.get(m.User, user_id) is not None:
                return  # created concurrently
            # The email belongs to a different id: keep ours unique without leaking the clash.
            self.s.add(m.User(id=user_id, email=f"{user_id}+{address}"))
            await self.s.commit()

    # ------------------------------------------------------------- portfolios

    async def create_portfolio(
        self, user_id: UUID, name: str, description: str | None = None
    ) -> Portfolio:
        exists = await self.s.scalar(
            select(m.Portfolio.id).where(m.Portfolio.user_id == user_id, m.Portfolio.name == name)
        )
        if exists is not None:
            raise ValueError(f"portfolio named {name!r} already exists for this user")
        row = m.Portfolio(user_id=user_id, name=name, description=description)
        self.s.add(row)
        await self.s.flush()
        self._audit(user_id, "portfolio.create", "portfolio", row.id, None, {"name": name})
        await self.s.commit()
        return _to_portfolio(row, [])

    async def list_portfolios(self, user_id: UUID) -> list[Portfolio]:
        rows = (
            await self.s.scalars(
                select(m.Portfolio)
                .where(m.Portfolio.user_id == user_id)
                .options(selectinload(m.Portfolio.trades))
                .order_by(m.Portfolio.created_at)
            )
        ).all()
        return [_to_portfolio(r, list(r.trades)) for r in rows]

    async def _portfolio_row(self, user_id: UUID, portfolio_id: UUID) -> m.Portfolio:
        row = await self.s.scalar(
            select(m.Portfolio)
            .where(m.Portfolio.id == portfolio_id, m.Portfolio.user_id == user_id)
            .options(selectinload(m.Portfolio.trades))
        )
        if row is None:
            raise KeyError("portfolio not found")
        return row

    async def get_portfolio(self, user_id: UUID, portfolio_id: UUID) -> Portfolio:
        row = await self._portfolio_row(user_id, portfolio_id)
        return _to_portfolio(row, list(row.trades))

    async def update_portfolio(
        self,
        user_id: UUID,
        portfolio_id: UUID,
        name: str | None = None,
        description: str | None = None,
    ) -> Portfolio:
        row = await self._portfolio_row(user_id, portfolio_id)
        before = {"name": row.name, "description": row.description}
        if name is not None and name != row.name:
            clash = await self.s.scalar(
                select(m.Portfolio.id).where(
                    m.Portfolio.user_id == user_id,
                    m.Portfolio.name == name,
                    m.Portfolio.id != portfolio_id,
                )
            )
            if clash is not None:
                raise ValueError(f"portfolio named {name!r} already exists for this user")
            row.name = name
        if description is not None:
            row.description = description
        after = {"name": row.name, "description": row.description}
        self._audit(user_id, "portfolio.update", "portfolio", row.id, before, after)
        await self.s.commit()
        return _to_portfolio(row, list(row.trades))

    async def delete_portfolio(self, user_id: UUID, portfolio_id: UUID) -> None:
        row = await self._portfolio_row(user_id, portfolio_id)
        if row.trades:
            raise ValueError("portfolio still has trades; trade history is never deleted")
        self._audit(user_id, "portfolio.delete", "portfolio", row.id, {"name": row.name}, None)
        await self.s.delete(row)
        await self.s.commit()

    # ----------------------------------------------------------------- trades

    async def add_trade(self, trade: Trade) -> Trade:
        await self._portfolio_row(trade.user_id, trade.portfolio_id)  # KeyError if not theirs
        row = m.Trade(
            id=trade.id,
            user_id=trade.user_id,
            portfolio_id=trade.portfolio_id,
            symbol=trade.symbol,
            trade_type=trade.trade_type,
            direction=trade.direction,
            entry_price=trade.entry_price,
            quantity=trade.quantity,
            entry_date=_as_dt(trade.entry_date or date.today()),
            notes=trade.notes,
            strike=trade.strike,
            expiry=trade.expiry,
            strategy=trade.strategy,
            layer=trade.layer,
            band=trade.band,
            risk_amount=trade.risk_amount,
            credit=trade.credit,
            entry_ev=trade.entry_ev,
            long_strike=trade.long_strike,
        )
        self.s.add(row)
        await self.s.flush()
        created = _to_trade(row)
        self._audit(trade.user_id, "trade.add", "trade", row.id, None, trade_snapshot(created))
        await self.s.commit()
        return created

    async def _trade_row(self, user_id: UUID, trade_id: UUID) -> m.Trade:
        row = await self.s.scalar(
            select(m.Trade).where(m.Trade.id == trade_id, m.Trade.user_id == user_id)
        )
        if row is None:
            raise KeyError("trade not found")
        return row

    async def get_trade(self, user_id: UUID, trade_id: UUID) -> Trade:
        return _to_trade(await self._trade_row(user_id, trade_id))

    async def list_trades(
        self,
        user_id: UUID,
        *,
        portfolio_id: UUID | None = None,
        status: str | None = None,
        symbol: str | None = None,
        sort: str = "-entry_date",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Trade], int]:
        cond = [m.Trade.user_id == user_id]
        if portfolio_id is not None:
            cond.append(m.Trade.portfolio_id == portfolio_id)
        if status == "open":
            cond.append(m.Trade.exit_price.is_(None))
        elif status == "closed":
            cond.append(m.Trade.exit_price.is_not(None))
        if symbol:
            cond.append(m.Trade.symbol == symbol.strip().upper())

        field_name = sort.lstrip("-+")
        if field_name not in _TRADE_SORTS:
            raise InvalidInputError(
                f"cannot sort by {field_name!r}; allowed: {sorted(_TRADE_SORTS)}"
            )
        column = getattr(m.Trade, field_name)
        order = column.desc() if sort.startswith("-") else column.asc()

        total = await self.s.scalar(select(func.count()).select_from(m.Trade).where(*cond)) or 0
        rows = (
            await self.s.scalars(
                select(m.Trade).where(*cond).order_by(order, m.Trade.id).limit(limit).offset(offset)
            )
        ).all()
        return [_to_trade(r) for r in rows], int(total)

    async def close_trade(
        self, user_id: UUID, trade_id: UUID, exit_price: float, exit_date: date
    ) -> Trade:
        row = await self._trade_row(user_id, trade_id)
        if row.exit_price is not None:
            raise ValueError("trade is already closed")
        entry = _as_date(row.entry_date)
        if entry is not None and exit_date < entry:
            raise InvalidInputError("exit date is before the entry date")
        before = trade_snapshot(_to_trade(row))
        row.exit_price = exit_price
        row.exit_date = _as_dt(exit_date)
        await self.s.flush()
        closed = _to_trade(row)
        self._audit(user_id, "trade.close", "trade", row.id, before, trade_snapshot(closed))
        await self.s.commit()
        return closed

    async def update_trade_notes(self, user_id: UUID, trade_id: UUID, notes: str | None) -> Trade:
        row = await self._trade_row(user_id, trade_id)
        before = {"notes": row.notes}
        row.notes = notes
        await self.s.flush()
        self._audit(user_id, "trade.notes", "trade", row.id, before, {"notes": notes})
        await self.s.commit()
        return _to_trade(row)

    # -------------------------------------------------------------- watchlists

    async def _watchlist_row(self, user_id: UUID, watchlist_id: UUID) -> m.Watchlist:
        row = await self.s.scalar(
            select(m.Watchlist)
            .where(m.Watchlist.id == watchlist_id, m.Watchlist.user_id == user_id)
            .options(selectinload(m.Watchlist.items))
        )
        if row is None:
            raise KeyError("watchlist not found")
        return row

    @staticmethod
    def _watchlist_dict(row: m.Watchlist) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "name": row.name,
            "symbols": [i.symbol for i in row.items],
            "created_at": _iso(row.created_at),
        }

    async def create_watchlist(
        self, user_id: UUID, name: str, symbols: list[str] | None = None
    ) -> dict[str, Any]:
        exists = await self.s.scalar(
            select(m.Watchlist.id).where(m.Watchlist.user_id == user_id, m.Watchlist.name == name)
        )
        if exists is not None:
            raise ValueError(f"watchlist named {name!r} already exists")
        row = m.Watchlist(user_id=user_id, name=name)
        for sym in dict.fromkeys(s.strip().upper() for s in (symbols or []) if s.strip()):
            row.items.append(m.WatchlistItem(symbol=sym))
        self.s.add(row)
        await self.s.flush()
        self._audit(user_id, "watchlist.create", "watchlist", row.id, None, {"name": name})
        await self.s.commit()
        return self._watchlist_dict(row)

    async def list_watchlists(self, user_id: UUID) -> list[dict[str, Any]]:
        rows = (
            await self.s.scalars(
                select(m.Watchlist)
                .where(m.Watchlist.user_id == user_id)
                .options(selectinload(m.Watchlist.items))
                .order_by(m.Watchlist.created_at)
            )
        ).all()
        return [self._watchlist_dict(r) for r in rows]

    async def get_watchlist(self, user_id: UUID, watchlist_id: UUID) -> dict[str, Any]:
        return self._watchlist_dict(await self._watchlist_row(user_id, watchlist_id))

    async def delete_watchlist(self, user_id: UUID, watchlist_id: UUID) -> None:
        row = await self._watchlist_row(user_id, watchlist_id)
        self._audit(user_id, "watchlist.delete", "watchlist", row.id, {"name": row.name}, None)
        await self.s.delete(row)
        await self.s.commit()

    async def add_symbol(self, user_id: UUID, watchlist_id: UUID, symbol: str) -> dict[str, Any]:
        row = await self._watchlist_row(user_id, watchlist_id)
        sym = symbol.strip().upper()
        if sym and sym not in {i.symbol for i in row.items}:
            row.items.append(m.WatchlistItem(symbol=sym))
            await self.s.flush()
            self._audit(user_id, "watchlist.add_symbol", "watchlist", row.id, None, {"symbol": sym})
            await self.s.commit()
        return self._watchlist_dict(row)

    async def remove_symbol(self, user_id: UUID, watchlist_id: UUID, symbol: str) -> dict[str, Any]:
        row = await self._watchlist_row(user_id, watchlist_id)
        sym = symbol.strip().upper()
        item = next((i for i in row.items if i.symbol == sym), None)
        if item is None:
            raise KeyError("symbol not in watchlist")
        row.items.remove(item)
        await self.s.flush()
        self._audit(user_id, "watchlist.remove_symbol", "watchlist", row.id, {"symbol": sym}, None)
        await self.s.commit()
        return self._watchlist_dict(row)

    # ------------------------------------------------------------ symbol flags

    async def set_symbol_flag(
        self, user_id: UUID, symbol: str, news_flag: bool, note: str | None = None
    ) -> dict[str, Any]:
        sym = symbol.strip().upper()
        row = await self.s.get(m.SymbolFlag, (user_id, sym))
        before = None if row is None else {"news_flag": row.news_flag, "note": row.note}
        if row is None:
            row = m.SymbolFlag(user_id=user_id, symbol=sym, news_flag=news_flag, note=note)
            self.s.add(row)
        else:
            row.news_flag = news_flag
            row.note = note
        await self.s.flush()
        self._audit(
            user_id,
            "symbol.flag",
            "symbol",
            sym,
            before,
            {"news_flag": news_flag, "note": note},
        )
        await self.s.commit()
        return {"symbol": sym, "news_flag": news_flag, "note": note}

    async def get_symbol_flags(
        self, user_id: UUID, symbols: list[str] | None = None
    ) -> dict[str, dict[str, Any]]:
        query = select(m.SymbolFlag).where(m.SymbolFlag.user_id == user_id)
        if symbols:
            query = query.where(m.SymbolFlag.symbol.in_([s.strip().upper() for s in symbols]))
        rows = (await self.s.scalars(query)).all()
        return {r.symbol: {"news_flag": r.news_flag, "note": r.note} for r in rows}

    # ------------------------------------------------------------------- logs

    def _audit(
        self,
        user_id: UUID,
        action: str,
        entity: str,
        entity_id: Any,
        before: dict[str, Any] | None,
        after: dict[str, Any] | None,
    ) -> None:
        """Queue an audit row in the current transaction (committed with the change)."""
        self.s.add(
            m.AuditLog(
                user_id=user_id,
                action=action,
                entity=entity,
                entity_id=None if entity_id is None else str(entity_id),
                before=None if before is None else {k: _jsonable(v) for k, v in before.items()},
                after=None if after is None else {k: _jsonable(v) for k, v in after.items()},
            )
        )

    async def log_signal(
        self,
        user_id: UUID,
        *,
        kind: str,
        decision: str,
        symbol: str | None = None,
        rule_id: str | None = None,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.s.add(
            m.SignalLog(
                user_id=user_id,
                kind=kind,
                decision=decision,
                symbol=symbol.upper() if symbol else None,
                rule_id=rule_id,
                message=message,
                details=details or {},
            )
        )
        await self.s.commit()

    @staticmethod
    def _log_filters(
        model: Any, user_id: UUID, start: datetime | None, end: datetime | None
    ) -> list[ColumnElement[bool]]:
        cond = [model.user_id == user_id]
        if start is not None:
            cond.append(model.occurred_at >= start)
        if end is not None:
            cond.append(model.occurred_at <= end)
        return cond

    async def list_signals(
        self,
        user_id: UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        symbol: str | None = None,
        rule_id: str | None = None,
        decision: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        cond = self._log_filters(m.SignalLog, user_id, start, end)
        if symbol:
            cond.append(m.SignalLog.symbol == symbol.strip().upper())
        if rule_id:
            cond.append(m.SignalLog.rule_id == rule_id)
        if decision:
            cond.append(m.SignalLog.decision == decision)
        total = await self.s.scalar(select(func.count()).select_from(m.SignalLog).where(*cond))
        rows = (
            await self.s.scalars(
                select(m.SignalLog)
                .where(*cond)
                .order_by(m.SignalLog.occurred_at.desc(), m.SignalLog.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [
            {
                "id": str(r.id),
                "occurred_at": _iso(r.occurred_at),
                "kind": r.kind,
                "symbol": r.symbol,
                "rule_id": r.rule_id,
                "decision": r.decision,
                "message": r.message,
                "details": r.details,
            }
            for r in rows
        ], int(total or 0)

    async def list_audit(
        self,
        user_id: UUID,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        entity: str | None = None,
        action: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        cond = self._log_filters(m.AuditLog, user_id, start, end)
        if entity:
            cond.append(m.AuditLog.entity == entity)
        if action:
            cond.append(m.AuditLog.action == action)
        total = await self.s.scalar(select(func.count()).select_from(m.AuditLog).where(*cond))
        rows = (
            await self.s.scalars(
                select(m.AuditLog)
                .where(*cond)
                .order_by(m.AuditLog.occurred_at.desc(), m.AuditLog.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [
            {
                "id": str(r.id),
                "occurred_at": _iso(r.occurred_at),
                "action": r.action,
                "entity": r.entity,
                "entity_id": r.entity_id,
                "before": r.before,
                "after": r.after,
            }
            for r in rows
        ], int(total or 0)

    # --------------------------------------------------------------- settings

    async def _settings_row(self, user_id: UUID) -> m.UserSettings:
        row = await self.s.get(m.UserSettings, user_id)
        if row is None:  # Postgres creates it via trigger; SQLite/dev needs this
            row = m.UserSettings(user_id=user_id)
            self.s.add(row)
            await self.s.flush()
        return row

    @staticmethod
    def settings_dict(row: m.UserSettings) -> dict[str, Any]:
        out = {k: _jsonable(getattr(row, k)) for k in SETTINGS_FIELDS}
        for k in ("account_size", "base_risk_pct", "growth_risk_pct", "min_equity"):
            out[k] = float(out[k])
        out["disclaimer_accepted_at"] = _iso(row.disclaimer_accepted_at)
        out["effective_thresholds"] = resolve_thresholds(out["thresholds"]).to_dict()
        return out

    async def get_settings(self, user_id: UUID) -> dict[str, Any]:
        row = await self._settings_row(user_id)
        await self.s.commit()
        return self.settings_dict(row)

    async def update_settings(self, user_id: UUID, changes: dict[str, Any]) -> dict[str, Any]:
        unknown = set(changes) - set(SETTINGS_FIELDS)
        if unknown:
            raise InvalidInputError(f"unknown settings: {sorted(unknown)}")
        row = await self._settings_row(user_id)
        before = {k: _jsonable(getattr(row, k)) for k in changes}
        for key, value in changes.items():
            setattr(row, key, value)
        await self.s.flush()
        after = {k: _jsonable(getattr(row, k)) for k in changes}
        if before != after:
            self._audit(user_id, "settings.update", "settings", user_id, before, after)
        await self.s.commit()
        return self.settings_dict(row)

    async def accept_disclaimer(self, user_id: UUID) -> dict[str, Any]:
        row = await self._settings_row(user_id)
        if row.disclaimer_accepted_at is None:
            row.disclaimer_accepted_at = datetime.now(timezone.utc)
            self._audit(user_id, "disclaimer.accept", "settings", user_id, None, None)
        await self.s.commit()
        return self.settings_dict(row)

    # ------------------------------------------------- account state for the rules

    async def realized_pnl(self, user_id: UUID) -> float:
        """Total P&L of closed trades (equity = account size + this)."""
        rows = (
            await self.s.scalars(
                select(m.Trade).where(m.Trade.user_id == user_id, m.Trade.exit_price.is_not(None))
            )
        ).all()
        return round(sum(calculate_pnl(_to_trade(r)) for r in rows), 2)

    async def open_band_exposure(self, user_id: UUID) -> dict[str, float]:
        """Capital at risk per band across open trades (``risk_amount`` is the capital basis)."""
        rows = (
            await self.s.execute(
                select(m.Trade.band, func.sum(m.Trade.risk_amount))
                .where(
                    m.Trade.user_id == user_id,
                    m.Trade.exit_price.is_(None),
                    m.Trade.band.is_not(None),
                    m.Trade.risk_amount.is_not(None),
                )
                .group_by(m.Trade.band)
            )
        ).all()
        return {band: float(total or 0) for band, total in rows if band is not None}

    # ----------------------------------------------------------- regime history

    @staticmethod
    def _regime_dict(row: m.MarketRegime) -> dict[str, Any]:
        return {
            "as_of": row.as_of.isoformat(),
            "score": _num(row.score),
            "state": row.state,
            "components": row.components,
            "weights": row.weights,
            "vix": _num(row.vix),
            "iv_rank": _num(row.iv_rank),
            "market_down": row.market_down,
            "source": row.source,
        }

    async def save_regime(self, regime: RegimeScore) -> str | None:
        """Upsert today's shared regime row. Returns the last known state before this update (or None).

        Only live scores are stored; an unavailable score never overwrites history.
        """
        if regime.score is None or regime.source != "live":
            return None
        as_of = date.fromisoformat(regime.as_of)
        previous = await self.s.scalar(
            select(m.MarketRegime)
            .where(m.MarketRegime.as_of < as_of)
            .order_by(m.MarketRegime.as_of.desc())
            .limit(1)
        )
        row = await self.s.get(m.MarketRegime, as_of)
        # The last state we knew about: today's stored row if there is one, otherwise the previous
        # day's. Comparing against today's row means a change is reported once, not on every request.
        prior_state = row.state if row is not None else (previous.state if previous else None)
        values = dict(
            score=regime.score,
            state=regime.state,
            components=regime.components,
            weights=regime.weights,
            vix=regime.vix,
            iv_rank=regime.iv_rank,
            market_down=regime.market_down,
            source=regime.source,
        )
        if row is None:
            self.s.add(m.MarketRegime(as_of=as_of, **values))
        else:
            for key, value in values.items():
                setattr(row, key, value)
        await self.s.commit()
        return prior_state

    async def latest_regime(self) -> dict[str, Any] | None:
        row = await self.s.scalar(
            select(m.MarketRegime).order_by(m.MarketRegime.as_of.desc()).limit(1)
        )
        return None if row is None else self._regime_dict(row)

    async def regime_history(self, limit: int = 90) -> list[dict[str, Any]]:
        rows = (
            await self.s.scalars(
                select(m.MarketRegime).order_by(m.MarketRegime.as_of.desc()).limit(limit)
            )
        ).all()
        return [self._regime_dict(r) for r in rows]

    # ------------------------------------------------------------ IV history

    async def iv_history(self, ticker: str, since: date) -> list[float]:
        """Daily at-the-money IV since ``since``; empty if it cannot be read.

        The savepoint keeps the session usable when migration 018 is not applied yet.
        """
        try:
            async with self.s.begin_nested():
                values = await self.s.scalars(
                    select(m.IvHistory.atm_iv).where(
                        m.IvHistory.ticker == ticker, m.IvHistory.as_of >= since
                    )
                )
                return [float(v) for v in values]
        except OperationalError, ProgrammingError:
            logger.warning("iv_history.unavailable", exc_info=True)
            return []

    # ------------------------------------------------------ open positions / capital

    async def open_trades(self, user_id: UUID) -> list[Trade]:
        trades, _ = await self.list_trades(
            user_id, status="open", sort="entry_date", limit=500, offset=0
        )
        return trades

    async def open_committed(self, user_id: UUID) -> float:
        """Capital at risk across all open trades (``risk_amount``; unset counts as 0)."""
        total = await self.s.scalar(
            select(func.sum(m.Trade.risk_amount)).where(
                m.Trade.user_id == user_id, m.Trade.exit_price.is_(None)
            )
        )
        return float(total or 0)

    # --------------------------------------------------------- alert acknowledgements

    @staticmethod
    def _ack_dict(row: m.AlertAck) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "trade_id": str(row.trade_id),
            "code": row.code,
            "severity": row.severity,
            "note": row.note,
            "acknowledged_at": _iso(row.acknowledged_at),
            "resolved_at": _iso(row.resolved_at),
        }

    async def ack_alert(
        self, user_id: UUID, trade_id: UUID, code: str, severity: str, note: str | None = None
    ) -> dict[str, Any]:
        """Acknowledge an alert on one of your OPEN trades. Idempotent while unresolved."""
        trade = await self._trade_row(user_id, trade_id)  # KeyError if not yours
        if trade.exit_price is not None:
            raise ValueError("the trade is already closed, so it has no active alerts")
        existing = await self.s.scalar(
            select(m.AlertAck).where(
                m.AlertAck.user_id == user_id,
                m.AlertAck.trade_id == trade_id,
                m.AlertAck.code == code,
                m.AlertAck.resolved_at.is_(None),
            )
        )
        if existing is not None:
            return self._ack_dict(existing)
        row = m.AlertAck(
            user_id=user_id, trade_id=trade_id, code=code, severity=severity, note=note
        )
        self.s.add(row)
        await self.s.flush()
        self._audit(
            user_id,
            "alert.ack",
            "trade",
            trade_id,
            None,
            {"code": code, "severity": severity, "note": note},
        )
        await self.s.commit()
        return self._ack_dict(row)

    async def active_acks(self, user_id: UUID) -> set[tuple[str, str]]:
        rows = (
            await self.s.execute(
                select(m.AlertAck.trade_id, m.AlertAck.code).where(
                    m.AlertAck.user_id == user_id, m.AlertAck.resolved_at.is_(None)
                )
            )
        ).all()
        return {(str(t), c) for t, c in rows}

    async def resolve_stale_acks(self, user_id: UUID, active: set[tuple[str, str]]) -> int:
        """Mark acknowledgements whose alert is no longer firing as resolved.

        A later recurrence then needs a fresh acknowledgement (BR-098).
        """
        rows = (
            await self.s.scalars(
                select(m.AlertAck).where(
                    m.AlertAck.user_id == user_id, m.AlertAck.resolved_at.is_(None)
                )
            )
        ).all()
        stale = [r for r in rows if (str(r.trade_id), r.code) not in active]
        for row in stale:
            row.resolved_at = datetime.now(timezone.utc)
        if stale:
            await self.s.commit()
        return len(stale)

    async def list_acks(
        self, user_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        cond = [m.AlertAck.user_id == user_id]
        total = await self.s.scalar(select(func.count()).select_from(m.AlertAck).where(*cond))
        rows = (
            await self.s.scalars(
                select(m.AlertAck)
                .where(*cond)
                .order_by(m.AlertAck.acknowledged_at.desc(), m.AlertAck.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
        return [self._ack_dict(r) for r in rows], int(total or 0)

    # ------------------------------------------------------------------ weekly picks

    @staticmethod
    def _pick_fields(row: m.WeeklyPick | m.DailyPick) -> dict[str, Any]:
        rationale, note = pick_text(row.rationale, row.contract_note)
        return {
            "id": str(row.id),
            "symbol": row.symbol,
            "company_name": row.company_name,
            "sector": row.sector,
            "side": row.side,
            "strike": _num(row.strike),
            "long_strike": _num(row.long_strike),
            "expiry": row.expiry.isoformat() if row.expiry else None,
            "entry_price": _num(row.entry_price),
            "target_price": _num(row.target_price),
            "stop_loss": _num(row.stop_loss),
            "underlying_price": _num(row.underlying_price),
            "delta": _num(row.delta),
            "contract_note": note,
            "spread": row.spread,
            "rationale": rationale,
            "confidence": _num(row.confidence),
            "generated_at": _iso(row.generated_at),
        }

    @classmethod
    def _pick_dict(cls, row: m.WeeklyPick) -> dict[str, Any]:
        return {**cls._pick_fields(row), "week_of": row.week_of.isoformat()}

    @classmethod
    def _daily_pick_dict(cls, row: m.DailyPick) -> dict[str, Any]:
        return {
            **cls._pick_fields(row),
            "pick_date": row.pick_date.isoformat(),
            "price_change_pct": _num(row.price_change_pct),
            "iv_change": _num(row.iv_change),
            "compared_to": row.compared_to.isoformat() if row.compared_to else None,
            "day_status": row.day_status,
            "days_listed": row.days_listed,
            "daily_score": row.daily_score,
            "daily_rank": row.daily_rank,
            "wait_reason": row.wait_reason,
        }

    async def list_daily_picks(
        self, *, pick_date: date | None = None, limit: int = 30
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]], str | None]:
        """``(picks, dropped, date)`` for ``pick_date`` (default: the latest), in list order."""
        if pick_date is None:
            pick_date = await self.s.scalar(select(func.max(m.DailyPick.pick_date)))
        if pick_date is None:
            return [], [], None
        rows = (
            await self.s.scalars(
                select(m.DailyPick)
                .where(m.DailyPick.pick_date == pick_date)
                .order_by(m.DailyPick.daily_rank)
                .limit(limit)
            )
        ).all()
        dropped = (
            await self.s.scalars(
                select(m.DailyDropped)
                .where(m.DailyDropped.pick_date == pick_date)
                .order_by(m.DailyDropped.symbol)
            )
        ).all()
        return (
            [self._daily_pick_dict(r) for r in rows],
            [{"symbol": d.symbol, "reason": d.reason} for d in dropped],
            pick_date.isoformat(),
        )

    async def get_daily_pick(self, pick_id: UUID) -> dict[str, Any]:
        row = await self.s.get(m.DailyPick, pick_id)
        if row is None:
            raise KeyError("pick not found")
        return self._daily_pick_dict(row)

    # ---- paper tracking (BR-121)

    async def list_paper_trades(self, daily: bool = False) -> list[dict[str, Any]]:
        model: Any = m.DailyPaperTrade if daily else m.PaperTrade
        rows = (await self.s.scalars(select(model))).all()
        return [
            {
                "strategy": r.strategy,
                "variant": r.variant,
                "published": r.published,
                "status": r.status,
                "closed_on": r.closed_on.isoformat() if r.closed_on else None,
                "realized_pnl": _num(r.realized_pnl),
                "max_loss": _num(r.max_loss),
                "daily_score": getattr(r, "daily_score", None),
                "day_status": getattr(r, "day_status", None),
                "wait_reason": getattr(r, "wait_reason", None),
            }
            for r in rows
        ]

    async def option_snapshot(
        self, symbol: str, expiry: date | None, since: datetime
    ) -> dict[str, Any] | None:
        """The saved chain for ``expiry`` (default: the nearest), with every saved expiry."""
        model = m.OptionSnapshot
        usable = (model.symbol == symbol, model.expiry >= date.today(), model.fetched_at >= since)
        try:
            expiries = (
                await self.s.scalars(select(model.expiry).where(*usable).order_by(model.expiry))
            ).all()
            chosen = expiry or (expiries[0] if expiries else None)
            if chosen is None or chosen not in expiries:
                return None
            row = (await self.s.scalars(select(model).where(*usable, model.expiry == chosen))).one()
        except OperationalError, ProgrammingError:  # migration 024 is not applied yet
            await self.s.rollback()
            logger.warning("options.snapshots_unavailable", symbol=symbol)
            return None
        fetched = row.fetched_at
        return {
            "expiry": chosen.isoformat(),
            "expiries": [e.isoformat() for e in expiries],
            "spot": float(row.spot),
            "rows": row.contracts,
            # SQLite drops the time zone; the column is always written in UTC.
            "as_of": fetched if fetched.tzinfo else fetched.replace(tzinfo=timezone.utc),
        }

    async def history_inputs(self, limit: int | None, daily: bool = False) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        dict[str, dict[str, Any]],
        list[dict[str, Any]],
    ]:
        """``(picks, trades, latest mark by trade id, share closes)`` for the history rows.

        For the daily list each row's period is its ``pick_date``, returned as ``week_of``.
        """
        pick_model: Any = m.DailyPick if daily else m.WeeklyPick
        trade_model: Any = m.DailyPaperTrade if daily else m.PaperTrade
        mark_model: Any = m.DailyPaperMark if daily else m.PaperMark
        period = "pick_date" if daily else "week_of"
        pick_rows = (
            await self.s.scalars(
                select(pick_model)
                .order_by(getattr(pick_model, period).desc(), pick_model.confidence.desc())
                .limit(limit)
            )
        ).all()
        picks = []
        for row in pick_rows:
            pick = self._pick_fields(row)
            pick["week_of"] = getattr(row, period).isoformat()
            pick["strategy"] = (pick["rationale"] or "").split(";")[0]
            picks.append(pick)
        trades = [
            {
                "id": str(r.id),
                "week_of": getattr(r, period).isoformat(),
                "symbol": r.symbol,
                "strategy": r.strategy,
                "variant": r.variant,
                "published": r.published,
                "expiry": r.expiry.isoformat(),
                "legs": r.legs,
                "opened_on": r.opened_on.isoformat(),
                "underlying_price": _num(r.underlying_price),
                "fee": _num(r.fee),
                "open_cash": _num(r.open_cash),
                "max_loss": _num(r.max_loss),
                "status": r.status,
                "closed_on": r.closed_on.isoformat() if r.closed_on else None,
                "exit_reason": r.exit_reason,
                "realized_pnl": _num(r.realized_pnl),
            }
            for r in (await self.s.scalars(select(trade_model))).all()
        ]
        latest = (
            select(mark_model.trade_id, func.max(mark_model.as_of).label("as_of"))
            .group_by(mark_model.trade_id)
            .subquery()
        )
        mark_rows = await self.s.scalars(
            select(mark_model).join(
                latest,
                (mark_model.trade_id == latest.c.trade_id) & (mark_model.as_of == latest.c.as_of),
            )
        )
        marks = {str(r.trade_id): {"close_cash": _num(r.close_cash)} for r in mark_rows.all()}

        # Only the closes the rows use: each symbol's newest, expiry days and split days.
        symbols = {p["symbol"] for p in picks} | {t["symbol"] for t in trades}
        expiries = {date.fromisoformat(str(t["expiry"])) for t in trades}
        newest = (
            select(m.StockClose.symbol, func.max(m.StockClose.as_of).label("as_of"))
            .group_by(m.StockClose.symbol)
            .subquery()
        )
        close_rows = await self.s.scalars(
            select(m.StockClose)
            .outerjoin(
                newest,
                (m.StockClose.symbol == newest.c.symbol) & (m.StockClose.as_of == newest.c.as_of),
            )
            .where(
                m.StockClose.symbol.in_(symbols),
                newest.c.symbol.is_not(None)
                | m.StockClose.as_of.in_(expiries)
                | m.StockClose.split_ratio.is_not(None),
            )
        )
        closes = [
            {
                "symbol": r.symbol,
                "as_of": r.as_of.isoformat(),
                "close": _num(r.close),
                "split_ratio": _num(r.split_ratio),
            }
            for r in close_rows.all()
        ]
        return picks, trades, marks, closes

    # ---- saved scenarios (FR-530)

    @staticmethod
    def _scenario_dict(row: m.Scenario) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "name": row.name,
            "params": dict(row.params or {}),
            "created_at": _iso(row.created_at),
        }

    async def save_scenario(
        self, user_id: UUID, name: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        exists = await self.s.scalar(
            select(m.Scenario.id).where(m.Scenario.user_id == user_id, m.Scenario.name == name)
        )
        if exists is not None:
            raise ValueError(f"a scenario named {name!r} already exists")
        row = m.Scenario(user_id=user_id, name=name, params=params)
        self.s.add(row)
        await self.s.flush()
        self._audit(user_id, "scenario.save", "scenario", row.id, None, {"name": name})
        await self.s.commit()
        return self._scenario_dict(row)

    async def list_scenarios(self, user_id: UUID) -> list[dict[str, Any]]:
        rows = (
            await self.s.scalars(
                select(m.Scenario)
                .where(m.Scenario.user_id == user_id)
                .order_by(m.Scenario.created_at)
            )
        ).all()
        return [self._scenario_dict(r) for r in rows]

    async def delete_scenario(self, user_id: UUID, scenario_id: UUID) -> None:
        row = await self.s.scalar(
            select(m.Scenario).where(m.Scenario.id == scenario_id, m.Scenario.user_id == user_id)
        )
        if row is None:
            raise KeyError(str(scenario_id))
        self._audit(user_id, "scenario.delete", "scenario", row.id, {"name": row.name}, None)
        await self.s.delete(row)
        await self.s.commit()

    async def closed_trades(self, user_id: UUID) -> list[Trade]:
        rows = (
            await self.s.scalars(
                select(m.Trade).where(m.Trade.user_id == user_id, m.Trade.exit_price.is_not(None))
            )
        ).all()
        return [_to_trade(r) for r in rows]

    async def get_company_names(self) -> dict[str, str]:
        """``{SYMBOL: company name}``. Names on past picks cover symbols outside the universe."""
        names: dict[str, str] = {}
        for symbol_col, name_col in (
            (m.WeeklyPick.symbol, m.WeeklyPick.company_name),
            (m.DailyPick.symbol, m.DailyPick.company_name),
            (m.TickerInfo.ticker, m.TickerInfo.company_name),  # last, so it wins
        ):
            rows = await self.s.execute(select(symbol_col, name_col).where(name_col.is_not(None)))
            names.update({str(symbol).upper(): str(name) for symbol, name in rows.all()})
        return names

    async def list_picks(
        self, *, week_of: date | None = None, limit: int = 20
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Picks for ``week_of`` (default: the latest week), best confidence first."""
        if week_of is None:
            week_of = await self.s.scalar(select(func.max(m.WeeklyPick.week_of)))
        if week_of is None:
            return [], None
        rows = (
            await self.s.scalars(
                select(m.WeeklyPick)
                .where(m.WeeklyPick.week_of == week_of)
                .order_by(m.WeeklyPick.confidence.desc(), m.WeeklyPick.symbol)
                .limit(limit)
            )
        ).all()
        return [self._pick_dict(r) for r in rows], week_of.isoformat()

    async def get_pick(self, pick_id: UUID) -> dict[str, Any]:
        row = await self.s.get(m.WeeklyPick, pick_id)
        if row is None:
            raise KeyError("pick not found")
        return self._pick_dict(row)
