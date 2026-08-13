"""
Phase 1/58 — ORM schema.

Tables mirror spec section 58. Kept intentionally normalized and simple
(SQLite-friendly) since this runs single-process, single-symbol for now.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Candle(Base):
    __tablename__ = "candles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(32), nullable=False, index=True)
    timeframe = Column(String(8), nullable=False, index=True)  # "1m","5m","15m"
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False, default=0.0)
    status = Column(String(8), nullable=False, default="OPEN")  # OPEN/CLOSED


class Signal(Base):
    __tablename__ = "signals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    symbol = Column(String(32), nullable=False)
    direction = Column(String(4))  # CE / PE
    market_regime = Column(String(20))
    ce_score = Column(Integer)
    pe_score = Column(Integer)
    vwap_state = Column(String(16))
    ema_state = Column(String(16))
    rsi = Column(Float)
    adx = Column(Float)
    atr = Column(Float)
    supertrend_alignment = Column(String(8))  # e.g. "3/3"
    volume_ratio = Column(Float)
    structure = Column(String(32))
    breakout_state = Column(String(32))
    oi_state = Column(String(32))
    liquidity_state = Column(String(16))
    ml_filter = Column(String(8))  # PASS/FAIL/SKIPPED
    decision = Column(String(16))  # TRADE / NO_TRADE
    rejection_reasons = Column(Text)  # JSON-encoded list


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_id = Column(Integer, index=True)
    order_id = Column(String(64), index=True)  # broker order id
    symbol = Column(String(64))
    exchange = Column(String(16))
    token = Column(String(32))
    expiry = Column(String(16))
    strike = Column(Float)
    option_type = Column(String(4))  # CE/PE
    side = Column(String(8))  # BUY/SELL
    order_type = Column(String(16))  # MARKET/LIMIT
    quantity = Column(Integer)
    price = Column(Float)
    status = Column(String(32))  # per order state machine
    mode = Column(String(8))  # PAPER/LIVE
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    error = Column(Text)


class Trade(Base):
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entry_order_id = Column(String(64))
    exit_order_id = Column(String(64))
    symbol = Column(String(64))
    option_type = Column(String(4))
    entry_price = Column(Float)
    exit_price = Column(Float)
    stop_loss = Column(Float)
    target = Column(Float)
    quantity = Column(Integer)
    entry_time = Column(DateTime(timezone=True))
    exit_time = Column(DateTime(timezone=True))
    pnl = Column(Float)
    pnl_pct = Column(Float)
    r_multiple = Column(Float)
    exit_reason = Column(String(32))  # SL_HIT/TARGET_HIT/TRAIL/MANUAL/SQUARE_OFF/...
    mode = Column(String(8))  # PAPER/LIVE


class Position(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(64))
    option_type = Column(String(4))
    quantity = Column(Integer)
    entry_price = Column(Float)
    current_sl = Column(Float)
    current_target = Column(Float)
    state = Column(String(32))  # per order state machine
    opened_at = Column(DateTime(timezone=True))
    mode = Column(String(8))


class RiskEvent(Base):
    __tablename__ = "risk_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=datetime.utcnow)
    event_type = Column(String(32))  # DAILY_LOSS_LIMIT/CONSEC_LOSSES/EMERGENCY_STOP/...
    details = Column(Text)


class SystemEvent(Base):
    __tablename__ = "system_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=datetime.utcnow)
    event_type = Column(String(32))  # AUTH/WEBSOCKET/HEALTH/...
    details = Column(Text)


class DailyPnl(Base):
    __tablename__ = "daily_pnl"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), unique=True, index=True)  # YYYY-MM-DD (IST)
    starting_capital = Column(Float)
    ending_capital = Column(Float)
    gross_profit = Column(Float)
    gross_loss = Column(Float)
    charges = Column(Float)
    net_pnl = Column(Float)
    total_trades = Column(Integer)
    winning_trades = Column(Integer)
    losing_trades = Column(Integer)
    max_drawdown = Column(Float)


class ErrorLog(Base):
    __tablename__ = "errors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=datetime.utcnow)
    module = Column(String(64))
    message = Column(Text)
    traceback = Column(Text)


class Device(Base):
    """Mobile app installs that have registered for push notifications."""

    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    push_token = Column(String(128), unique=True, nullable=False, index=True)
    platform = Column(String(16))  # "ios" / "android"
    registered_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    last_seen_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class PendingOrderApproval(Base):
    """
    An entry the signal engine wants to place but which is held for
    manual mobile-app approval before it reaches order_manager.
    Only used when settings.mode.require_order_approval is True.
    """

    __tablename__ = "pending_order_approvals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_id = Column(Integer, index=True)
    direction = Column(String(4))  # CE/PE
    strike = Column(Float)
    expiry = Column(String(16))
    entry_price = Column(Float)
    stop_loss = Column(Float)
    target = Column(Float)
    quantity = Column(Integer)
    signal_score = Column(Integer)
    reasoning = Column(Text)  # human-readable summary shown in the app
    status = Column(String(16), default="PENDING")  # PENDING/APPROVED/REJECTED/EXPIRED
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    decided_at = Column(DateTime(timezone=True))
    expires_at = Column(DateTime(timezone=True))


class BacktestResult(Base):
    __tablename__ = "backtest_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(64), index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow)
    start_date = Column(String(10))
    end_date = Column(String(10))
    total_trades = Column(Integer)
    win_rate = Column(Float)
    profit_factor = Column(Float)
    expectancy = Column(Float)
    max_drawdown = Column(Float)
    sharpe = Column(Float)
    sortino = Column(Float)
    net_pnl = Column(Float)
    params_json = Column(Text)
