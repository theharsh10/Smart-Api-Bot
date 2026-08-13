"""
Phase 2 — Angel One SmartAPI authentication.

Wraps SmartConnect.generateSession() with:
- TOTP generation from the stored secret (pyotp)
- Safe re-auth (session refresh via refresh_token)
- Zero secret leakage into logs/exceptions
- A clear, typed session object other modules depend on

Reference: SmartApi.SmartConnect (smartapi-python package).
"""

from __future__ import annotations

from dataclasses import dataclass

import pyotp
from SmartApi import SmartConnect

from config.settings import AngelCredentials, settings
from database.db import get_session
from database.models import SystemEvent
from utils.logger import get_logger

log = get_logger(__name__)


class AngelAuthError(Exception):
    """Raised when authentication fails for any reason."""


@dataclass
class AngelSession:
    """Holds the live SmartConnect client plus its tokens."""

    client: SmartConnect
    jwt_token: str
    refresh_token: str
    feed_token: str
    client_code: str

    def __repr__(self) -> str:  # never let tokens leak via repr/logs
        return f"AngelSession(client_code={self.client_code}, ***tokens redacted***)"

    __str__ = __repr__


class AngelAuth:
    """
    Usage:
        auth = AngelAuth(settings.angel)
        session = auth.login()
        ... use session.client for REST calls ...
        session = auth.refresh(session)   # when jwt nears expiry
        auth.logout(session)
    """

    def __init__(self, credentials: AngelCredentials | None = None):
        self.credentials = credentials or settings.angel

    def _generate_totp(self) -> str:
        if not self.credentials.totp_secret:
            raise AngelAuthError("TOTP secret is not configured (.env ANGEL_TOTP_SECRET).")
        try:
            return pyotp.TOTP(self.credentials.totp_secret).now()
        except Exception as exc:  # malformed secret, etc.
            raise AngelAuthError("Failed to generate TOTP from configured secret.") from exc

    def login(self) -> AngelSession:
        if not self.credentials.is_complete():
            raise AngelAuthError(
                "Angel One credentials are incomplete — check ANGEL_API_KEY, "
                "ANGEL_CLIENT_CODE, ANGEL_PASSWORD, ANGEL_TOTP_SECRET in .env."
            )

        totp = self._generate_totp()
        client = SmartConnect(api_key=self.credentials.api_key)

        try:
            resp = client.generateSession(
                self.credentials.client_code,
                self.credentials.password,
                totp,
            )
        except Exception as exc:
            log.error("Angel One login request failed (network/library error).")
            self._log_system_event("AUTH_FAILURE", "login request raised an exception")
            raise AngelAuthError("Login request to Angel One failed.") from exc

        if not resp or not resp.get("status"):
            reason = (resp or {}).get("message", "unknown error")
            log.error("Angel One login rejected: %s", reason)
            self._log_system_event("AUTH_FAILURE", f"login rejected: {reason}")
            raise AngelAuthError(f"Angel One login rejected: {reason}")

        data = resp["data"]
        session = AngelSession(
            client=client,
            jwt_token=data["jwtToken"],
            refresh_token=data["refreshToken"],
            feed_token=data.get("feedToken", ""),
            client_code=self.credentials.client_code,
        )

        log.info("Angel One authentication successful for client_code=%s", session.client_code)
        self._log_system_event("AUTH_SUCCESS", f"client_code={session.client_code}")
        return session

    def refresh(self, session: AngelSession) -> AngelSession:
        """Refresh the JWT using the stored refresh token without a full re-login."""
        try:
            resp = session.client.generateToken(session.refresh_token)
        except Exception as exc:
            log.error("Angel One token refresh failed.")
            self._log_system_event("AUTH_REFRESH_FAILURE", "refresh raised an exception")
            raise AngelAuthError("Token refresh failed.") from exc

        if not resp or not resp.get("status"):
            reason = (resp or {}).get("message", "unknown error")
            log.error("Angel One token refresh rejected: %s", reason)
            self._log_system_event("AUTH_REFRESH_FAILURE", reason)
            raise AngelAuthError(f"Token refresh rejected: {reason}")

        data = resp["data"]
        session.jwt_token = data["jwtToken"]
        session.refresh_token = data.get("refreshToken", session.refresh_token)
        session.feed_token = data.get("feedToken", session.feed_token)
        log.info("Angel One token refreshed for client_code=%s", session.client_code)
        self._log_system_event("AUTH_REFRESH_SUCCESS", f"client_code={session.client_code}")
        return session

    def logout(self, session: AngelSession) -> None:
        try:
            session.client.terminateSession(session.client_code)
            log.info("Angel One session terminated for client_code=%s", session.client_code)
            self._log_system_event("AUTH_LOGOUT", f"client_code={session.client_code}")
        except Exception:
            log.warning("Angel One logout raised an exception (session may already be dead).")

    @staticmethod
    def _log_system_event(event_type: str, details: str) -> None:
        try:
            with get_session() as db:
                db.add(SystemEvent(event_type=event_type, details=details))
        except Exception:
            # DB logging must never crash auth flow
            log.warning("Could not write system event to DB.")
