from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class SystemStatus(BaseModel):
    mode: str  # "PAPER" or "LIVE"
    market_open: bool
    websocket_connected: bool
    last_tick_seconds_ago: float | None
    open_positions: int
    trades_today: int
    daily_pnl: float
    daily_loss_limit_hit: bool
    emergency_stop: bool


class CandlePoint(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class SignalOut(BaseModel):
    id: int
    timestamp: datetime
    direction: str | None
    market_regime: str | None
    ce_score: int | None
    pe_score: int | None
    decision: str | None
    rejection_reasons: str | None


class PositionOut(BaseModel):
    id: int
    symbol: str
    option_type: str
    quantity: int
    entry_price: float
    current_sl: float | None
    current_target: float | None
    state: str
    mode: str


class TradeOut(BaseModel):
    id: int
    symbol: str
    option_type: str
    entry_price: float | None
    exit_price: float | None
    quantity: int | None
    pnl: float | None
    r_multiple: float | None
    exit_reason: str | None
    mode: str


class DailyPnlOut(BaseModel):
    date: str
    net_pnl: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    max_drawdown: float


class PendingApprovalOut(BaseModel):
    id: int
    direction: str
    strike: float
    expiry: str
    entry_price: float
    stop_loss: float
    target: float
    quantity: int
    signal_score: int
    reasoning: str
    status: str
    created_at: datetime
    expires_at: datetime | None


class ApprovalDecision(BaseModel):
    approve: bool


class DeviceRegister(BaseModel):
    push_token: str
    platform: str  # "ios" | "android"


class EmergencyStopRequest(BaseModel):
    confirm: bool
