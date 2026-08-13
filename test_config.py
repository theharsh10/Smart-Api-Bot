from config.settings import get_settings, TradingModeConfig


def test_score_weights_sum_to_100():
    settings = get_settings()
    total = sum(settings.score_weights.model_dump().values())
    assert total == 100


def test_paper_trading_default_true():
    settings = get_settings()
    assert settings.mode.paper_trading is True
    assert settings.mode.live_trading is False


def test_live_trading_refused_without_confirmation():
    mode = TradingModeConfig(live_trading=True, live_confirmation="wrong phrase")
    assert mode.live_trading_permitted() is False


def test_live_trading_permitted_with_exact_phrase():
    mode = TradingModeConfig(
        live_trading=True,
        live_confirmation="I_UNDERSTAND_REAL_MONEY_RISK",
    )
    assert mode.live_trading_permitted() is True


def test_credentials_never_printed_in_repr():
    from config.settings import AngelCredentials

    creds = AngelCredentials(
        api_key="secret_key",
        client_code="C123",
        password="pin1234",
        totp_secret="totp_secret_value",
    )
    text = repr(creds)
    assert "secret_key" not in text
    assert "pin1234" not in text
    assert "totp_secret_value" not in text
