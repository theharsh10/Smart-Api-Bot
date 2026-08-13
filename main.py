"""
Entry point.

Current status: SCAFFOLD ONLY (Phase 1). This validates configuration
and reports readiness. It intentionally does NOT connect to Angel One,
build candles, or place any trade yet — those land in later phases per
the development sequence (spec section 70).
"""

from __future__ import annotations

from config.settings import settings
from utils.logger import get_logger

log = get_logger(__name__)


def main() -> None:
    log.info("Trading bot scaffold starting up.")

    try:
        settings.validate_startup()
    except ValueError as exc:
        log.error("Configuration invalid: %s", exc)
        raise SystemExit(1)

    log.info("Config OK — symbol=%s exchange=%s", settings.symbol, settings.exchange)
    log.info(
        "Mode — PAPER_TRADING=%s LIVE_TRADING=%s",
        settings.mode.paper_trading,
        settings.mode.live_trading,
    )

    if not settings.angel.is_complete():
        log.warning(
            "Angel One credentials are not filled in yet (.env). "
            "Auth (Phase 2) cannot run until they are set."
        )

    log.info(
        "Risk config — max_risk_per_trade=%.3f%% max_daily_loss=%.2f%% "
        "max_trades_per_day=%d max_open_positions=%d",
        settings.risk.max_risk_per_trade_pct * 100,
        settings.risk.max_daily_loss_pct * 100,
        settings.risk.max_trades_per_day,
        settings.risk.max_open_positions,
    )

    log.info(
        "Scaffold check complete. Next: Phase 2 (Angel One authentication)."
    )


if __name__ == "__main__":
    main()
