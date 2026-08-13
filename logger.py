"""
Structured logging setup.

Rules enforced here (see spec section 84 SECURITY / 36 AUTH):
- Never log API keys, passwords, TOTP secrets, JWT/feed tokens.
- Logs go to both console and a rotating file under logs/.
"""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

_SECRET_PATTERNS = [
    re.compile(r"(api[_-]?key\s*[:=]\s*)([^\s,}]+)", re.IGNORECASE),
    re.compile(r"(password\s*[:=]\s*)([^\s,}]+)", re.IGNORECASE),
    re.compile(r"(totp[_-]?secret\s*[:=]\s*)([^\s,}]+)", re.IGNORECASE),
    re.compile(r"(jwt[_-]?token\s*[:=]\s*)([^\s,}]+)", re.IGNORECASE),
    re.compile(r"(feed[_-]?token\s*[:=]\s*)([^\s,}]+)", re.IGNORECASE),
]


class RedactingFilter(logging.Filter):
    """Scrubs known secret patterns out of every log record before it's emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pattern in _SECRET_PATTERNS:
            msg = pattern.sub(r"\1***REDACTED***", msg)
        record.msg = msg
        record.args = ()
        return True


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:  # already configured
        return logger

    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    console.addFilter(RedactingFilter())

    file_handler = RotatingFileHandler(
        LOG_DIR / "trading_bot.log", maxBytes=5_000_000, backupCount=10
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    file_handler.addFilter(RedactingFilter())

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger
