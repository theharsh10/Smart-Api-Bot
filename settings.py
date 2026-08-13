"""
Central configuration for the trading bot.

Loads secrets from .env (never hardcoded) and strategy/risk parameters
from defaults below, which are all overridable via environment
variables or a future config.yaml layer. Pydantic validates types and
ranges so a bad config fails fast at startup instead of mid-session.
"""

from __future__ import annotations

import os
from datetime import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

# Load .env from project root before anything reads os.environ
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _env(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _env_float(key: str, default: float) -> float:
    val = os.getenv(key)
    return float(val) if val not in (None, "") else default


def _env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    return int(val) if val not in (None, "") else default


class AngelCredentials(BaseModel):
    """Angel One SmartAPI credentials — sourced only from environment."""

    api_key: str = Field(default_factory=lambda: _env("ANGEL_API_KEY"))
    client_code: str = Field(default_factory=lambda: _env("ANGEL_CLIENT_CODE"))
    password: str = Field(default_factory=lambda: _env("ANGEL_PASSWORD"))
    totp_secret: str = Field(default_factory=lambda: _env("ANGEL_TOTP_SECRET"))
    registered_static_ip: str = Field(
        default_factory=lambda: _env("REGISTERED_STATIC_IP")
    )

    def is_complete(self) -> bool:
        """True only if every credential field has been filled in."""
        return all(
            [self.api_key, self.client_code, self.password, self.totp_secret]
        )

    def __repr__(self) -> str:  # never leak secrets in logs/tracebacks
        return "AngelCredentials(***redacted***)"

    __str__ = __repr__


class TelegramConfig(BaseModel):
    enabled: bool = Field(default_factory=lambda: _env_bool("TELEGRAM_ENABLED"))
    bot_token: str = Field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    chat_id: str = Field(default_factory=lambda: _env("TELEGRAM_CHAT_ID"))

    def __repr__(self) -> str:
        return f"TelegramConfig(enabled={self.enabled}, ***redacted***)"

    __str__ = __repr__


class TimeframeConfig(BaseModel):
    entry: str = "1m"
    setup: str = "5m"
    regime: str = "15m"


class SupertrendParams(BaseModel):
    period: int
    multiplier: float


class IndicatorConfig(BaseModel):
    ema_fast: int = 9
    ema_mid: int = 21
    ema_slow: int = 50
    rsi_period: int = 14
    atr_period: int = 14
    adx_period: int = 14
    adx_min: float = _env_float("ADX_MIN", 20.0)
    supertrends: list[SupertrendParams] = Field(
        default_factory=lambda: [
            SupertrendParams(period=7, multiplier=3),
            SupertrendParams(period=10, multiplier=3),
            SupertrendParams(period=12, multiplier=4),
        ]
    )
    volume_ma_period: int = 20


class ScoreWeights(BaseModel):
    """100-point signal score weights — must sum to 100."""

    regime_15m: int = 20
    structure_5m: int = 15
    vwap: int = 10
    supertrend_alignment: int = 15
    ema_alignment: int = 10
    rsi: int = 10
    adx: int = 5
    volume: int = 5
    breakout_retest: int = 5
    liquidity_confirmation: int = 5

    @field_validator("liquidity_confirmation")
    @classmethod
    def _check_total(cls, v, info):
        # validated properly in RiskConfig.__init__ style check below;
        # kept simple here since pydantic v2 cross-field validation
        # needs a model_validator — see tests/test_config.py
        return v


class ScoreThresholds(BaseModel):
    no_trade_max: int = 59
    watch_max: int = 69
    weak_max: int = 79
    high_confidence_max: int = 89
    premium_min: int = 90
    signal_threshold: int = _env_int("SIGNAL_THRESHOLD", 80)
    premium_signal_threshold: int = _env_int("PREMIUM_SIGNAL_THRESHOLD", 90)


class RiskConfig(BaseModel):
    max_risk_per_trade_pct: float = _env_float("MAX_RISK_PER_TRADE", 0.005)
    max_daily_loss_pct: float = _env_float("MAX_DAILY_LOSS", 0.02)
    max_consecutive_losses: int = _env_int("MAX_CONSECUTIVE_LOSSES", 3)
    max_trades_per_day: int = _env_int("MAX_TRADES_PER_DAY", 5)
    max_open_positions: int = _env_int("MAX_OPEN_POSITIONS", 1)
    max_lots_per_trade: int = _env_int("MAX_LOTS_PER_TRADE", 2)
    min_rr: float = _env_float("MIN_RR", 2.0)
    max_spread_percent: float = _env_float("MAX_SPREAD_PERCENT", 2.0)
    min_option_volume: int = _env_int("MIN_OPTION_VOLUME", 500)
    max_slippage_percent: float = _env_float("MAX_SLIPPAGE_PERCENT", 1.0)
    allow_reentry: bool = _env_bool("ALLOW_REENTRY", False)
    allow_rebuy: bool = _env_bool("ALLOW_REBUY", False)
    overnight_position: bool = _env_bool("OVERNIGHT_POSITION", False)


class TimingConfig(BaseModel):
    no_trade_first_n_minutes: int = _env_int("NO_TRADE_FIRST_N_MINUTES", 10)
    last_entry_time: time = time(14, 45)
    square_off_time: time = time(15, 15)
    market_open: time = time(9, 15)
    market_close: time = time(15, 30)


class TradingModeConfig(BaseModel):
    paper_trading: bool = _env_bool("PAPER_TRADING", True)
    live_trading: bool = _env_bool("LIVE_TRADING", False)
    live_confirmation: str = _env("LIVE_CONFIRMATION")
    registered_static_ip_required: bool = True
    # When True, a qualifying signal is held as a PendingOrderApproval and
    # pushed to the mobile app instead of being sent straight to the
    # order manager; it only executes once the person taps Approve.
    require_order_approval: bool = _env_bool("REQUIRE_ORDER_APPROVAL", True)
    order_approval_timeout_seconds: int = _env_int("ORDER_APPROVAL_TIMEOUT_SECONDS", 120)

    REQUIRED_PHRASE: str = "I_UNDERSTAND_REAL_MONEY_RISK"

    def live_trading_permitted(self) -> bool:
        """
        Hard gate: LIVE trading is only ever permitted when the operator
        has explicitly typed the confirmation phrase into .env AND
        live_trading is set True. Any mismatch silently refuses LIVE.
        """
        return (
            self.live_trading
            and self.live_confirmation == self.REQUIRED_PHRASE
        )


class DatabaseConfig(BaseModel):
    url: str = _env("DATABASE_URL", "sqlite:///./trading_bot.db")


class ApiConfig(BaseModel):
    """Config for the FastAPI backend the mobile app talks to."""

    auth_token: str = Field(default_factory=lambda: _env("API_AUTH_TOKEN"))
    host: str = _env("API_HOST", "0.0.0.0")
    port: int = _env_int("API_PORT", 8000)

    def __repr__(self) -> str:
        return "ApiConfig(***redacted***)"

    __str__ = __repr__


class Settings(BaseModel):
    symbol: str = "NIFTY"
    exchange: str = "NSE"
    timezone: str = "Asia/Kolkata"

    angel: AngelCredentials = Field(default_factory=AngelCredentials)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    timeframes: TimeframeConfig = Field(default_factory=TimeframeConfig)
    indicators: IndicatorConfig = Field(default_factory=IndicatorConfig)
    score_weights: ScoreWeights = Field(default_factory=ScoreWeights)
    score_thresholds: ScoreThresholds = Field(default_factory=ScoreThresholds)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    timing: TimingConfig = Field(default_factory=TimingConfig)
    mode: TradingModeConfig = Field(default_factory=TradingModeConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)

    def validate_score_weights(self) -> None:
        total = sum(self.score_weights.model_dump().values())
        if total != 100:
            raise ValueError(
                f"Signal score weights must sum to 100, got {total}"
            )

    def validate_startup(self) -> None:
        """
        Call once at process start. Raises if the config is unsafe or
        incomplete, rather than letting the bot limp along and fail
        silently later.
        """
        self.validate_score_weights()

        if self.mode.live_trading and not self.mode.live_trading_permitted():
            raise ValueError(
                "LIVE_TRADING=True but LIVE_CONFIRMATION does not match "
                f"the required phrase '{self.mode.REQUIRED_PHRASE}'. "
                "Refusing to start in an ambiguous live-trading state."
            )

        if self.mode.live_trading and not self.angel.is_complete():
            raise ValueError(
                "LIVE_TRADING=True but Angel One credentials are incomplete."
            )


def get_settings() -> Settings:
    """Factory so tests can construct fresh Settings without env leakage."""
    settings = Settings()
    settings.validate_score_weights()
    return settings


# Module-level singleton for convenience imports: `from config.settings import settings`
settings = get_settings()
