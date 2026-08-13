"""
Simple shared-secret bearer auth for the mobile API.

This is intentionally not OAuth/JWT — it's a single long-lived token
the operator generates once and pastes into the mobile app's Settings
screen. Adequate for a single-user personal trading bot; do not expose
this API on the open internet without additionally putting it behind a
VPN or reverse-proxy with TLS, since the token is a static bearer secret.
"""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from config.settings import settings


async def require_auth(authorization: str | None = Header(default=None)) -> None:
    if not settings.api.auth_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API_AUTH_TOKEN is not configured on the server.",
        )

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header.",
        )

    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.api.auth_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token.",
        )
