from unittest.mock import MagicMock, patch

import pytest

from auth.angel_auth import AngelAuth, AngelAuthError
from config.settings import AngelCredentials


def _creds():
    return AngelCredentials(
        api_key="key123",
        client_code="C001",
        password="pin1234",
        totp_secret="JBSWY3DPEHPK3PXP",  # valid base32 test secret
    )


def test_login_missing_credentials_raises():
    auth = AngelAuth(AngelCredentials())
    with pytest.raises(AngelAuthError):
        auth.login()


@patch("auth.angel_auth.SmartConnect")
def test_login_success(mock_smartconnect_cls):
    mock_client = MagicMock()
    mock_client.generateSession.return_value = {
        "status": True,
        "data": {
            "jwtToken": "jwt-abc",
            "refreshToken": "refresh-abc",
            "feedToken": "feed-abc",
        },
    }
    mock_smartconnect_cls.return_value = mock_client

    auth = AngelAuth(_creds())
    session = auth.login()

    assert session.jwt_token == "jwt-abc"
    assert session.refresh_token == "refresh-abc"
    assert session.client_code == "C001"
    # secrets must never appear in repr
    assert "jwt-abc" not in repr(session)


@patch("auth.angel_auth.SmartConnect")
def test_login_rejected_raises(mock_smartconnect_cls):
    mock_client = MagicMock()
    mock_client.generateSession.return_value = {
        "status": False,
        "message": "Invalid TOTP",
    }
    mock_smartconnect_cls.return_value = mock_client

    auth = AngelAuth(_creds())
    with pytest.raises(AngelAuthError, match="Invalid TOTP"):
        auth.login()


@patch("auth.angel_auth.SmartConnect")
def test_refresh_updates_tokens(mock_smartconnect_cls):
    mock_client = MagicMock()
    mock_client.generateSession.return_value = {
        "status": True,
        "data": {"jwtToken": "jwt-1", "refreshToken": "refresh-1", "feedToken": "feed-1"},
    }
    mock_client.generateToken.return_value = {
        "status": True,
        "data": {"jwtToken": "jwt-2", "refreshToken": "refresh-2", "feedToken": "feed-2"},
    }
    mock_smartconnect_cls.return_value = mock_client

    auth = AngelAuth(_creds())
    session = auth.login()
    refreshed = auth.refresh(session)

    assert refreshed.jwt_token == "jwt-2"
    assert refreshed.refresh_token == "refresh-2"
