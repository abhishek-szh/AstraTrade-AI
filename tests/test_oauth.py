from datetime import datetime, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from services.api import app as api
from services.api.upstox_oauth import CALLBACK, ExchangeFailed, OAuthConfig, expiration
from astra.market import demo_bars

ORIGIN = "http://127.0.0.1:8767"
HEADERS = {"Origin": ORIGIN, "X-Astra-Control": "1"}
PASSWORD = "oauth-testing-password"


@pytest.fixture
def terminal(tmp_path, monkeypatch):
    monkeypatch.delenv("ASTRA_LOCAL_NO_PASSWORD", raising=False)
    monkeypatch.setenv("UPSTOX_CLIENT_ID", "broker-key")
    monkeypatch.setenv("UPSTOX_CLIENT_SECRET", "broker-secret")
    with TestClient(api.create_app(tmp_path / "paper.sqlite", PASSWORD, ORIGIN),
                    base_url=ORIGIN, follow_redirects=False) as client:
        yield client


def sign_in(client):
    client.post("/api/login", headers=HEADERS, json={"password": PASSWORD}).raise_for_status()


def initiate(client):
    response = client.post("/api/upstox/oauth/start", headers=HEADERS).raise_for_status()
    query = parse_qs(urlsplit(response.json()["authorization_url"]).query)
    assert query["redirect_uri"] == [ORIGIN + CALLBACK]
    assert query["response_type"] == ["code"]
    assert "broker-secret" not in response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    return query["state"][0]


def test_oauth_is_session_bound_and_disconnected_token_is_unusable(terminal, monkeypatch):
    assert terminal.post("/api/upstox/oauth/start", headers=HEADERS).status_code == 401
    sign_in(terminal)
    assert terminal.post("/api/upstox/oauth/start").status_code == 403
    state = initiate(terminal)
    with patch.object(OAuthConfig, "exchange", return_value="test-token") as exchange:
        callback = terminal.get(CALLBACK, params={"code": "test-code", "state": state})
        assert callback.status_code == 303
        assert callback.headers["location"] == "/?upstox=connected"
        assert "test-code" not in callback.text and "test-token" not in callback.text
        assert callback.headers["referrer-policy"] == "no-referrer"
        exchange.assert_called_once_with("test-code")
    monkeypatch.setattr(api, "ReadOnlyUpstox", lambda token: SimpleNamespace(
        equity_account=lambda: {"token_was_bound": token == "test-token"}))
    assert terminal.get("/api/upstox/account").json() == {"token_was_bound": True}
    assert terminal.get(CALLBACK, params={"code": "test-code", "state": state}).headers["location"].endswith("invalid")
    assert terminal.post("/api/upstox/oauth/disconnect", headers=HEADERS).status_code == 200
    assert terminal.get("/api/upstox/account").status_code == 403


def test_state_binding_and_logout_prevent_exchange(terminal):
    sign_in(terminal)
    state = initiate(terminal)
    with patch.object(OAuthConfig, "exchange") as exchange:
        assert terminal.get(CALLBACK, params={"code": "test-code", "state": "wrong"}).headers["location"].endswith("invalid")
        assert terminal.get(CALLBACK, params={"code": "test-code", "state": state}).headers["location"].endswith("invalid")
        state = initiate(terminal)
        terminal.post("/api/logout", headers=HEADERS).raise_for_status()
        assert terminal.get(CALLBACK, params={"code": "test-code", "state": state}).headers["location"].endswith("invalid")
        exchange.assert_not_called()


def test_failed_exchange_does_not_expose_broker_error(terminal):
    sign_in(terminal)
    state = initiate(terminal)
    with patch.object(OAuthConfig, "exchange", side_effect=ExchangeFailed("private broker detail")):
        response = terminal.get(CALLBACK, params={"code": "test-code", "state": state})
    assert response.headers["location"].endswith("failed")
    assert "private broker detail" not in response.text
    assert terminal.get("/api/upstox/account").status_code == 403


def test_official_sdk_exchange_contract():
    sdk = pytest.importorskip("upstox_client")
    payload = SimpleNamespace(data=b'{"access_token":"test-token"}')
    cfg = OAuthConfig("key", "secret", ORIGIN + CALLBACK)
    with patch.object(sdk.ApiClient, "request", return_value=payload) as transport:
        assert cfg.exchange("test-code") == "test-token"
        assert transport.call_args.args == ("POST", "https://api.upstox.com/v2/login/authorization/token")
        args = dict(transport.call_args.kwargs["post_params"])
        assert args["client_secret"] == "secret"
        assert args["redirect_uri"] == ORIGIN + CALLBACK
        assert args["grant_type"] == "authorization_code"


def test_cutoff_changes_at_0330_ist():
    before = datetime(2026, 11, 22, 21, 59, tzinfo=timezone.utc)
    after = datetime(2026, 11, 22, 22, 1, tzinfo=timezone.utc)
    assert expiration(before).astimezone(timezone.utc) == datetime(2026, 11, 22, 22, tzinfo=timezone.utc)
    assert expiration(after).astimezone(timezone.utc) == datetime(2026, 11, 23, 22, tzinfo=timezone.utc)


def test_watchlist_and_history_use_approved_instruments(terminal, monkeypatch):
    sign_in(terminal)
    state = initiate(terminal)
    with patch.object(OAuthConfig, "exchange", return_value="test-token"):
        terminal.get(CALLBACK, params={"code": "test-code", "state": state})
    bar = next(demo_bars())
    monkeypatch.setattr(api, "ReadOnlyUpstox", lambda token: SimpleNamespace(
        search=lambda _symbol: [{"instrument_key": bar.instrument, "trading_symbol": "TEST", "name": "Test equity"}],
        history=lambda *_args: [bar],
    ))
    path = "/api/upstox/watchlist"
    assert terminal.post(path, headers=HEADERS, json={"instrument": "NSE_FO|1", "symbol": "TEST"}).status_code == 422
    assert terminal.post(path, headers=HEADERS, json={"instrument": bar.instrument, "symbol": "TEST"}).json()[0]["symbol"] == "TEST"
    assert terminal.get(path).json()[0]["instrument"] == bar.instrument
    params = {"instrument": bar.instrument, "start": "2024-01-01", "end": "2024-01-02"}
    history = terminal.get("/api/upstox/history", params=params).raise_for_status()
    assert history.headers["content-type"].startswith("text/csv")
    assert bar.instrument in history.text
    assert terminal.delete(path, headers=HEADERS, params={"instrument": bar.instrument}).json() == []

