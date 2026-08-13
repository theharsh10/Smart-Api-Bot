# Build Progress

Phase numbers refer to spec section 70 (development sequence).

## ✅ Implemented + tested (40 tests passing)

| Phase | Module | Notes |
|---|---|---|
| 1 | `config/settings.py` | Typed config, .env-sourced secrets, LIVE-trading confirmation gate |
| 1 | `database/models.py`, `database/db.py` | Full schema from spec §58, session mgmt |
| 1 | `utils/logger.py`, `utils/time_utils.py` | Secret-redacting logs, IST-aware time |
| 2 | `auth/angel_auth.py` | SmartConnect login/refresh/logout, TOTP, zero secret leakage |
| 3 | `instruments/instrument_manager.py` | Instrument master download+cache, dynamic CE/PE token resolution, ATM strike calc |
| 4 | `data/historical_data.py` | REST historical candle fetch via `getCandleData` |
| 6 | `data/candle_builder.py` | 1m/5m/15m tick aggregation, IST boundaries, no dup/missing candles |
| 7 | `indicators/*.py` | EMA, RSI, ATR, ADX/+DI/-DI, triple Supertrend, volume ratio, session VWAP — all no-lookahead (tested) |
| mobile | `api/app.py`, `api/auth.py`, `api/schemas.py` | FastAPI backend for the mobile app: status, candles, signals, positions, trades, daily P&L, order-approval workflow, emergency stop, live WebSocket heartbeat (tested) |
| mobile | `notifications/push.py` | Expo push notifications (signal alerts, approval requests, trade closes, risk events) |
| mobile | `database/models.py` (`Device`, `PendingOrderApproval`) | Push-token registry + human-in-the-loop approval queue |
| mobile | `../mobile_app/` (separate Expo/React Native project) | Dashboard, Signals, Positions, Approvals, Settings screens — see its own README |

## ⏳ Stubbed, not yet implemented

Everything from Phase 5 (WebSocket live streaming) and Phases 8-20:
regime engine, price action/structure, CE/PE signal engines, 100-point
scorer, option selector + liquidity filter, options intelligence (OI/IV),
risk manager + position sizer + circuit breaker, execution engine
(final 17-step decision gate), order/position managers, backtesting +
walk-forward engine, ML filter, Telegram, health monitor, dashboard.

## How to verify what's built so far

```bash
cp .env.example .env   # fill in real Angel One creds when you have them
pip install -r requirements.txt
python -m pytest tests/ -v
python main.py
```

## Mobile app

A companion Expo/React Native app lives in `../mobile_app/`. It talks
to this backend over the `api/` endpoints below and never runs any
trading logic itself — the engine stays on the server 24×7.

```bash
cp .env.example .env      # set API_AUTH_TOKEN to a long random value
pip install -r requirements.txt
python -m api.run          # serves the mobile API on :8000
```

Important: the order-approval workflow (`PendingOrderApproval`,
`REQUIRE_ORDER_APPROVAL=True` by default) currently has no producer —
Phase 10's CE/PE signal engines need to create rows there instead of
going straight to the (also not-yet-built) order manager. That wiring
is called out as a TODO in `api/app.py`'s `decide_approval()`.

## Suggested next phase

Phase 5 (`broker/websocket_client.py` — SmartWebSocketV2) is the natural
next step: it feeds live ticks into the candle builder that's already
built and tested. After that, Phase 8 (regime engine) → Phase 10
(CE/PE engines, which should write to `PendingOrderApproval` when
`require_order_approval` is on) → Phase 17 (execution engine, which
picks up APPROVED rows and hands them to the order manager).
