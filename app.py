"""
Mobile API backend.

Run with:  uvicorn api.app:app --host 0.0.0.0 --port 8000
(or `python -m api.run` — see api/run.py)

This is the single integration point between the trading engine
(running 24x7 on a server/VPS) and the mobile app. Every state-changing
endpoint requires the bearer token configured in .env (API_AUTH_TOKEN).

Endpoints:
  GET  /status                        system/health snapshot
  GET  /candles                       recent OHLCV for charting
  GET  /signals                       recent signal log entries
  GET  /positions                     open positions
  GET  /trades                        closed trade history
  GET  /daily-pnl                     daily P&L history
  GET  /approvals/pending             orders awaiting mobile approval
  POST /approvals/{id}/decision       approve or reject a pending order
  POST /devices/register              register a push token
  POST /emergency-stop                trip the emergency stop (spec §34)
  WS   /ws/live                       live status/signal push stream
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from api.auth import require_auth
from api.schemas import (
    ApprovalDecision,
    CandlePoint,
    DailyPnlOut,
    DeviceRegister,
    EmergencyStopRequest,
    PendingApprovalOut,
    PositionOut,
    SignalOut,
    SystemStatus,
    TradeOut,
)
from config.settings import settings
from database.db import get_session, init_db
from database.models import (
    Candle,
    DailyPnl,
    Device,
    PendingOrderApproval,
    Position,
    RiskEvent,
    Signal,
    SystemEvent,
    Trade,
)
from notifications.push import notify_order_approval_needed, notify_risk_event
from utils.logger import get_logger
from utils.time_utils import IST, now_ist

log = get_logger(__name__)

app = FastAPI(title="NIFTY Trading Bot API", version="0.1.0")

# Mobile app runs on-device, not on a web origin we can predict — CORS is
# open here because auth is enforced per-request via the bearer token.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    log.info("Mobile API starting on %s:%s", settings.api.host, settings.api.port)
    if not settings.api.auth_token:
        log.warning(
            "API_AUTH_TOKEN is not set — every request will be rejected "
            "until it's configured in .env."
        )


# ---------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------

def _is_emergency_stopped(db) -> bool:
    last = (
        db.query(SystemEvent)
        .filter(SystemEvent.event_type.in_(["EMERGENCY_STOP_SET", "EMERGENCY_STOP_CLEARED"]))
        .order_by(SystemEvent.timestamp.desc())
        .first()
    )
    return bool(last and last.event_type == "EMERGENCY_STOP_SET")


@app.get("/status", response_model=SystemStatus, dependencies=[Depends(require_auth)])
def get_status():
    from utils.time_utils import is_market_open

    with get_session() as db:
        today = now_ist().strftime("%Y-%m-%d")
        open_positions = db.query(Position).filter(Position.state != "POSITION_CLOSED").count()
        daily = db.query(DailyPnl).filter(DailyPnl.date == today).first()
        trades_today = daily.total_trades if daily else 0
        daily_pnl = daily.net_pnl if daily else 0.0

        last_candle = (
            db.query(Candle).filter(Candle.timeframe == "1m").order_by(Candle.timestamp.desc()).first()
        )
        last_tick_seconds_ago = None
        if last_candle is not None:
            ts = last_candle.timestamp
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=IST)
            last_tick_seconds_ago = (now_ist() - ts).total_seconds()

        return SystemStatus(
            mode="LIVE" if settings.mode.live_trading_permitted() else "PAPER",
            market_open=is_market_open(),
            websocket_connected=last_tick_seconds_ago is not None and last_tick_seconds_ago < 30,
            last_tick_seconds_ago=last_tick_seconds_ago,
            open_positions=open_positions,
            trades_today=trades_today,
            daily_pnl=daily_pnl,
            daily_loss_limit_hit=(
                daily_pnl < 0
                and abs(daily_pnl) >= settings.risk.max_daily_loss_pct * 100000  # placeholder capital base
            ),
            emergency_stop=_is_emergency_stopped(db),
        )


# ---------------------------------------------------------------------
# Charting data
# ---------------------------------------------------------------------

@app.get("/candles", response_model=list[CandlePoint], dependencies=[Depends(require_auth)])
def get_candles(timeframe: str = "1m", limit: int = 200):
    if timeframe not in ("1m", "5m", "15m"):
        raise HTTPException(400, "timeframe must be one of 1m, 5m, 15m")
    limit = max(1, min(limit, 1000))

    with get_session() as db:
        rows = (
            db.query(Candle)
            .filter(Candle.timeframe == timeframe)
            .order_by(Candle.timestamp.desc())
            .limit(limit)
            .all()
        )
    rows.reverse()
    return [
        CandlePoint(
            timestamp=r.timestamp, open=r.open, high=r.high, low=r.low,
            close=r.close, volume=r.volume,
        )
        for r in rows
    ]


# ---------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------

@app.get("/signals", response_model=list[SignalOut], dependencies=[Depends(require_auth)])
def get_signals(limit: int = 50):
    limit = max(1, min(limit, 200))
    with get_session() as db:
        rows = db.query(Signal).order_by(Signal.timestamp.desc()).limit(limit).all()
    return [
        SignalOut(
            id=r.id, timestamp=r.timestamp, direction=r.direction,
            market_regime=r.market_regime, ce_score=r.ce_score, pe_score=r.pe_score,
            decision=r.decision, rejection_reasons=r.rejection_reasons,
        )
        for r in rows
    ]


# ---------------------------------------------------------------------
# Positions / trades / P&L
# ---------------------------------------------------------------------

@app.get("/positions", response_model=list[PositionOut], dependencies=[Depends(require_auth)])
def get_positions():
    with get_session() as db:
        rows = db.query(Position).filter(Position.state != "POSITION_CLOSED").all()
    return [
        PositionOut(
            id=r.id, symbol=r.symbol, option_type=r.option_type, quantity=r.quantity,
            entry_price=r.entry_price, current_sl=r.current_sl, current_target=r.current_target,
            state=r.state, mode=r.mode,
        )
        for r in rows
    ]


@app.get("/trades", response_model=list[TradeOut], dependencies=[Depends(require_auth)])
def get_trades(limit: int = 50):
    limit = max(1, min(limit, 200))
    with get_session() as db:
        rows = db.query(Trade).order_by(Trade.exit_time.desc()).limit(limit).all()
    return [
        TradeOut(
            id=r.id, symbol=r.symbol, option_type=r.option_type,
            entry_price=r.entry_price, exit_price=r.exit_price, quantity=r.quantity,
            pnl=r.pnl, r_multiple=r.r_multiple, exit_reason=r.exit_reason, mode=r.mode,
        )
        for r in rows
    ]


@app.get("/daily-pnl", response_model=list[DailyPnlOut], dependencies=[Depends(require_auth)])
def get_daily_pnl(limit: int = 30):
    limit = max(1, min(limit, 180))
    with get_session() as db:
        rows = db.query(DailyPnl).order_by(DailyPnl.date.desc()).limit(limit).all()
    rows.reverse()
    return [
        DailyPnlOut(
            date=r.date, net_pnl=r.net_pnl, total_trades=r.total_trades,
            winning_trades=r.winning_trades, losing_trades=r.losing_trades,
            max_drawdown=r.max_drawdown,
        )
        for r in rows
    ]


# ---------------------------------------------------------------------
# Order approval workflow
# ---------------------------------------------------------------------

@app.get(
    "/approvals/pending",
    response_model=list[PendingApprovalOut],
    dependencies=[Depends(require_auth)],
)
def get_pending_approvals():
    with get_session() as db:
        now = now_ist()
        # SQLite drops tzinfo on round-trip even for DateTime(timezone=True)
        # columns, so expires_at may come back naive — normalize to IST
        # before comparing rather than assuming the driver preserved it.
        candidates = db.query(PendingOrderApproval).filter(
            PendingOrderApproval.status == "PENDING"
        ).all()

        for row in candidates:
            expires_at = row.expires_at
            if expires_at is not None and expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=IST)
            if expires_at is not None and expires_at < now:
                row.status = "EXPIRED"
                row.decided_at = now

        # autoflush is off on this session (see database/db.py), so the
        # EXPIRED updates above won't be visible to the query below
        # unless flushed explicitly first.
        db.flush()

        rows = (
            db.query(PendingOrderApproval)
            .filter(PendingOrderApproval.status == "PENDING")
            .order_by(PendingOrderApproval.created_at.desc())
            .all()
        )
        return [
            PendingApprovalOut(
                id=r.id, direction=r.direction, strike=r.strike, expiry=r.expiry,
                entry_price=r.entry_price, stop_loss=r.stop_loss, target=r.target,
                quantity=r.quantity, signal_score=r.signal_score, reasoning=r.reasoning,
                status=r.status, created_at=r.created_at, expires_at=r.expires_at,
            )
            for r in rows
        ]


@app.post("/approvals/{approval_id}/decision", dependencies=[Depends(require_auth)])
def decide_approval(approval_id: int, decision: ApprovalDecision):
    with get_session() as db:
        row = db.query(PendingOrderApproval).filter(PendingOrderApproval.id == approval_id).first()
        if row is None:
            raise HTTPException(404, "Pending approval not found.")
        if row.status != "PENDING":
            raise HTTPException(409, f"Approval already resolved as {row.status}.")

        now = now_ist()
        expires_at = row.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=IST)
        if expires_at is not None and now > expires_at:
            row.status = "EXPIRED"
            row.decided_at = now
            raise HTTPException(410, "This approval window has expired.")

        row.status = "APPROVED" if decision.approve else "REJECTED"
        row.decided_at = now
        db.add(SystemEvent(
            event_type="ORDER_APPROVAL_DECISION",
            details=f"approval_id={approval_id} status={row.status}",
        ))

        # NOTE: Phase 17 (execution_engine) is not yet implemented. Once it
        # is, an APPROVED decision here should hand off to order_manager
        # to actually place the order. Recorded as PROGRESS.md next step.
        result = {"id": row.id, "status": row.status}
    return result


# ---------------------------------------------------------------------
# Device registration (push notifications)
# ---------------------------------------------------------------------

@app.post("/devices/register", dependencies=[Depends(require_auth)])
def register_device(device: DeviceRegister):
    if device.platform not in ("ios", "android"):
        raise HTTPException(400, "platform must be 'ios' or 'android'")

    with get_session() as db:
        existing = db.query(Device).filter(Device.push_token == device.push_token).first()
        if existing:
            existing.last_seen_at = now_ist()
            existing.platform = device.platform
        else:
            db.add(Device(push_token=device.push_token, platform=device.platform))
    return {"registered": True}


def _all_push_tokens() -> list[str]:
    with get_session() as db:
        return [d.push_token for d in db.query(Device).all()]


# ---------------------------------------------------------------------
# Emergency stop (spec §34)
# ---------------------------------------------------------------------

@app.post("/emergency-stop", dependencies=[Depends(require_auth)])
def emergency_stop(req: EmergencyStopRequest):
    if not req.confirm:
        raise HTTPException(400, "confirm=true is required to trip the emergency stop.")

    with get_session() as db:
        db.add(SystemEvent(event_type="EMERGENCY_STOP_SET", details="Triggered via mobile app."))
        db.add(RiskEvent(event_type="EMERGENCY_STOP", details="Triggered via mobile app."))

    tokens = _all_push_tokens()
    try:
        notify_risk_event(tokens, "EMERGENCY_STOP", "Emergency stop activated from mobile app.")
    except Exception:
        log.warning("Emergency stop push notification failed (state change still applied).")

    log.critical("EMERGENCY STOP triggered via mobile API.")
    return {"emergency_stop": True}


@app.post("/emergency-stop/clear", dependencies=[Depends(require_auth)])
def clear_emergency_stop():
    with get_session() as db:
        db.add(SystemEvent(event_type="EMERGENCY_STOP_CLEARED", details="Cleared via mobile app."))
    log.info("Emergency stop cleared via mobile API.")
    return {"emergency_stop": False}


# ---------------------------------------------------------------------
# Live WebSocket stream (status heartbeat + push-style events)
# ---------------------------------------------------------------------

class _ConnectionManager:
    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict) -> None:
        dead = []
        for ws in self.active:
            try:
                await ws.send_text(json.dumps(message, default=str))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = _ConnectionManager()


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket, token: str = ""):
    if token != settings.api.auth_token or not settings.api.auth_token:
        await websocket.close(code=4401)
        return

    await manager.connect(websocket)
    try:
        while True:
            # Heartbeat every 5s with a fresh status snapshot. Once
            # Phase 5 (WebSocket ticks) and Phase 10 (signal engines)
            # land, this becomes event-driven instead of polled.
            status_payload = get_status().dict()
            await websocket.send_text(json.dumps({"type": "status", "payload": status_payload}, default=str))
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
