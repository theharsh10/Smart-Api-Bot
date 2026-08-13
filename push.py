"""
Push notifications to the mobile app via Expo's push service.

Why Expo push and not raw FCM/APNs: the mobile app is built with Expo
(React Native), and Expo's push service accepts a single HTTP call and
routes to Android/iOS for you — no separate Firebase/Apple certificate
setup needed to get this working end-to-end.

Devices register a push token from the app (Settings screen) and it's
stored via POST /devices/register in the API; this module reads those
tokens and sends to all of them.
"""

from __future__ import annotations

import requests

from database.db import get_session
from database.models import SystemEvent
from utils.logger import get_logger

log = get_logger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


class PushError(Exception):
    pass


def send_push(
    tokens: list[str],
    title: str,
    body: str,
    data: dict | None = None,
) -> dict:
    """
    Sends one push message to one or more Expo push tokens.
    Returns the raw Expo response for the caller to inspect per-token
    errors (e.g. DeviceNotRegistered) if needed.
    """
    if not tokens:
        log.info("No push tokens registered — skipping push '%s'.", title)
        return {"data": []}

    valid_tokens = [t for t in tokens if t.startswith("ExponentPushToken")]
    if not valid_tokens:
        log.warning("No valid Expo push tokens among %d provided.", len(tokens))
        return {"data": []}

    messages = [
        {
            "to": token,
            "sound": "default",
            "title": title,
            "body": body,
            "data": data or {},
            "priority": "high",
        }
        for token in valid_tokens
    ]

    try:
        resp = requests.post(
            EXPO_PUSH_URL,
            json=messages,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            timeout=10,
        )
        resp.raise_for_status()
        result = resp.json()
    except Exception as exc:
        log.error("Push notification send failed: %s", exc)
        raise PushError("Failed to send push notification via Expo.") from exc

    log.info("Push sent: '%s' to %d device(s).", title, len(valid_tokens))
    try:
        with get_session() as db:
            db.add(SystemEvent(event_type="PUSH_SENT", details=f"{title} -> {len(valid_tokens)} device(s)"))
    except Exception:
        log.warning("Could not log push event to DB.")

    return result


def notify_signal(tokens: list[str], direction: str, score: int, regime: str) -> dict:
    return send_push(
        tokens,
        title=f"NIFTY {direction} Signal — {score}/100",
        body=f"Regime: {regime}. Tap to review.",
        data={"type": "SIGNAL", "direction": direction, "score": score},
    )


def notify_order_approval_needed(tokens: list[str], order_id: int, direction: str, entry: float, sl: float, target: float) -> dict:
    return send_push(
        tokens,
        title=f"Approve {direction} order?",
        body=f"Entry ₹{entry} · SL ₹{sl} · Target ₹{target}",
        data={"type": "ORDER_APPROVAL", "order_id": order_id},
    )


def notify_trade_closed(tokens: list[str], direction: str, pnl: float, reason: str) -> dict:
    sign = "+" if pnl >= 0 else ""
    return send_push(
        tokens,
        title=f"{direction} trade closed: {sign}₹{pnl:.0f}",
        body=f"Reason: {reason}",
        data={"type": "TRADE_CLOSED", "pnl": pnl},
    )


def notify_risk_event(tokens: list[str], event_type: str, details: str) -> dict:
    return send_push(
        tokens,
        title=f"Risk alert: {event_type}",
        body=details,
        data={"type": "RISK_EVENT", "event_type": event_type},
    )
